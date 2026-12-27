"""Run scenarios on a namespace cluster and keep every raw measurement.

Layout of a run directory:
  config.json, environment.json, status.json
  raw/<scenario>/rep<N>/{ping.json, throughput.json, ddp.json, samples.csv, qdisc.json}
"""

import json
import os
import platform
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path

from ..cluster.netns import NetnsCluster
from ..cluster.nodes import Coordinator
from ..monitor.probe import parse_ping, ping_command
from ..monitor.sampler import Sampler
from ..netem import Scenario, ScenarioRunner, load_scenario

REPO = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIOS = ("baseline", "high_latency", "packet_loss", "limited_bandwidth", "combined")


@dataclass
class ExperimentConfig:
    name: str = "experiment"
    nodes: int = 2
    scenarios: list = field(default_factory=lambda: list(DEFAULT_SCENARIOS))
    repetitions: int = 3
    ping_count: int = 100
    throughput_seconds: float = 4.0
    steps: int = 30
    batch: int = 32
    hidden: int = 256
    seed: int = 42
    sample_interval: float = 0.5
    timeout_s: int = 300
    backend: str = "gloo"  # or "zmq"; MPI runs are started with mpiexec

    def validate(self):
        if self.backend not in ("gloo", "zmq"):
            raise ValueError("backend must be gloo or zmq")
        if not isinstance(self.name, str) or not 0 < len(self.name) <= 60:
            raise ValueError("name must be 1-60 characters")
        limits = {"nodes": (2, 16), "repetitions": (1, 50), "ping_count": (0, 10000),
                  "steps": (0, 10000), "batch": (1, 4096), "hidden": (1, 4096),
                  "seed": (0, 2**31), "timeout_s": (10, 3600)}
        for key, (low, high) in limits.items():
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{key} must be an integer from {low} to {high}")
        for key, low, high in (("throughput_seconds", 0, 600), ("sample_interval", 0.05, 60)):
            value = getattr(self, key)
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
        if not isinstance(self.scenarios, list) or not self.scenarios:
            raise ValueError("scenarios must be a non-empty list")

    def resolve_scenarios(self):
        """Names, files or inline scenario objects, with unique names."""
        resolved = [Scenario.from_dict(s) if isinstance(s, dict) else load_scenario(s)
                    for s in self.scenarios]
        if len({s.name for s in resolved}) != len(resolved):
            raise ValueError("scenario names must be unique")
        return resolved

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("experiment config must be a JSON object")
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"unknown setting(s): {', '.join(sorted(unknown))}")
        config = cls(**data)
        config.validate()
        config.resolve_scenarios()
        return config


def _write(path, data):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def environment():
    info = {"date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kernel": platform.release(), "machine": platform.machine(),
            "python": platform.python_version(), "cpu_count": os.cpu_count(),
            "topology": "single host; Linux network namespaces joined by veth and a bridge; "
                        "netem on each node's egress"}
    try:
        from importlib.metadata import version
        info["torch"] = version("torch")
    except Exception:
        info["torch"] = None
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=False)
    info["base_commit"] = commit.stdout.strip() or None
    return info


def _child_env():
    path = os.pathsep.join(filter(None, [str(REPO), os.environ.get("PYTHONPATH")]))
    return {"PYTHONPATH": path, "OMP_NUM_THREADS": "1"}


def _ping(cluster, count, interval=0.05):
    a, b = cluster.nodes[0], cluster.nodes[1]
    result = a.run(ping_command(b.address, count, interval), timeout=count * (interval + 2) + 10)
    return parse_ping(result.stdout)


def _throughput(cluster, seconds):
    a, b = cluster.nodes[0], cluster.nodes[1]
    module = [sys.executable, "-m", "ddlsim.bench.tcp_probe"]
    server = b.popen(module + ["serve", b.address], _child_env(), stdout=subprocess.PIPE, text=True)
    try:
        if server.stdout.readline().strip() != "ready":
            raise RuntimeError("throughput server did not start")
        a.popen(module + ["send", b.address, "--seconds", str(seconds)], _child_env()).wait(
            seconds + 120)
        output, _ = server.communicate(timeout=120)
        return json.loads(output.strip().splitlines()[-1])
    finally:
        if server.poll() is None:
            server.kill()


def _ddp(cluster, config, status_path):
    coordinator = Coordinator(cluster.nodes, status_path)

    def job(rank, node):
        argv = [sys.executable, "-m", "ddlsim.bench.ddp_workload", "--steps", str(config.steps),
                "--batch", str(config.batch), "--hidden", str(config.hidden),
                "--seed", str(config.seed), "--backend", config.backend]
        env = dict(_child_env(), RANK=rank, WORLD_SIZE=len(cluster.nodes),
                   MASTER_ADDR=cluster.nodes[0].address, MASTER_PORT=29500,
                   GLOO_SOCKET_IFNAME=node.interface)
        return argv, env

    status = coordinator.run(job, config.timeout_s)
    return {"succeeded": coordinator.succeeded, "nodes": status}


def _measure(cluster, scenario, config, target):
    controllers = [node.controller() for node in cluster.nodes]
    sources = {node.name: (f"/proc/{node.pid}/net/dev", node.interface, controller)
               for node, controller in zip(cluster.nodes, controllers)}
    errors = []
    with Sampler(sources, target / "samples.csv", config.sample_interval):
        runner = ScenarioRunner(scenario, controllers)
        with runner:
            _write(target / "qdisc.json", {
                node.name: c.root_qdisc() for node, c in zip(cluster.nodes, controllers)})
            if len(scenario.steps) > 1:
                # Timeline scenario: watch reachability while conditions change.
                total = sum(duration for duration, _ in scenario.steps)
                _write(target / "ping.json", _ping(cluster, int(total / 0.1), 0.1))
                runner.wait()
            else:
                if config.ping_count:
                    _write(target / "ping.json", _ping(cluster, config.ping_count))
                if config.throughput_seconds:
                    _write(target / "throughput.json",
                           _throughput(cluster, config.throughput_seconds))
                if config.steps:
                    ddp = _ddp(cluster, config, target / "nodes.json")
                    _write(target / "ddp.json", ddp)
                    if not ddp["succeeded"]:
                        errors.append("ddp workload failed (see ddp.json)")
        _write(target / "events.json", runner.events)
    return errors


def run_experiment(config, out_dir, log=print):
    """Must be called inside the sandbox. Returns the final status dict."""
    config.validate()
    scenarios = config.resolve_scenarios()
    out = Path(out_dir)
    if (out / "raw").exists():
        raise ValueError(f"{out} already contains results; choose a new directory")
    out.mkdir(parents=True, exist_ok=True)
    _write(out / "config.json",
           dict(asdict(config), scenarios=[s.to_dict() for s in scenarios]))
    _write(out / "environment.json", environment())
    status = {"state": "running", "pid": os.getpid(), "done": 0,
              "total": len(scenarios) * config.repetitions, "current": None,
              "errors": [], "started": time.time()}
    _write(out / "status.json", status)
    try:
        with NetnsCluster(config.nodes) as cluster:
            # Interleave repetitions so slow drift of the host affects all scenarios alike.
            for repetition in range(1, config.repetitions + 1):
                for scenario in scenarios:
                    status["current"] = f"{scenario.name} #{repetition}"
                    _write(out / "status.json", status)
                    log(f"[{status['done'] + 1}/{status['total']}] {status['current']}")
                    target = out / "raw" / scenario.name / f"rep{repetition}"
                    target.mkdir(parents=True)
                    status["errors"] += [f"{status['current']}: {e}" for e in
                                         _measure(cluster, scenario, config, target)]
                    status["done"] += 1
        status["state"] = "failed" if status["errors"] else "completed"
    except KeyboardInterrupt:
        status["state"] = "stopped"
    except Exception as exc:
        status["state"] = "failed"
        status["errors"].append(f"{type(exc).__name__}: {exc}")
        raise
    finally:
        status.update(current=None, finished=time.time())
        _write(out / "status.json", status)
    return status
