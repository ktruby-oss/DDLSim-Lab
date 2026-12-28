"""DDLSim-Lab: the entry point that connects the whole platform.

    python main.py                  quick experiment with real netem delay
    python main.py run [options]    your own experiment (also: python main.py --config FILE)
    python main.py <command> ...    scenarios, report, compare, apply, recover,
                                    monitor (--xdp), export (Prometheus), web (dashboard)

An experiment goes through four stages here: fault injection (ddlsim.netem),
monitoring (ddlsim.monitor), benchmarking (ddlsim.bench) and reporting (ddlsim.analysis).
Experiments need Linux with sch_netem, and root or unprivileged user namespaces.
The original single-host demo is kept in examples/original_demo.py.
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from ddlsim.analysis.report import generate
from ddlsim.bench.runner import ExperimentConfig, run_experiment
from ddlsim.cli import main as cli
from ddlsim.cluster.netns import enter_sandbox

ROOT = Path(__file__).resolve().parent
QUICKSTART = ["run", "--name", "quickstart", "--scenario", "baseline",
              "--scenario", "high_latency", "--repetitions", "1", "--steps", "10"]
DEMO_KEYS = {"world_size", "epochs", "skip_probability", "latency_ms_min", "latency_ms_max",
             "learning_rate", "batch_size", "timeout_seconds", "log_dir"}


def is_demo_config(argv):
    """True if --config points at a settings file written for the original demo."""
    for index, arg in enumerate(argv):
        name, _, value = arg.partition("=")
        if name != "--config":
            continue
        value = value or (argv[index + 1] if index + 1 < len(argv) else "")
        try:
            data = json.loads(Path(value).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False  # the CLI reports unreadable files
        return isinstance(data, dict) and bool(DEMO_KEYS & set(data))
    return False


def load_experiment(args):
    """Merge the config file with command line options and validate the result."""
    data = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}
    for key in ("name", "nodes", "repetitions", "steps", "backend"):
        if getattr(args, key) is not None:
            data[key] = getattr(args, key)
    if args.scenario:
        data["scenarios"] = args.scenario
    return ExperimentConfig.from_dict(data)


def summary_table(summary):
    """One line per scenario: round trip time and training step time."""
    def cell(scenario, metric, stat):
        value = summary[scenario].get(metric, {}).get(stat)
        return "-" if value is None else f"{value:.2f}"

    lines = [f"{'scenario':20} {'RTT ms':>10} {'step ms':>10} {'step P95 ms':>12}"]
    for name in summary:
        lines.append(f"{name:20} {cell(name, 'rtt_ms', 'median'):>10} "
                     f"{cell(name, 'step_ms', 'median'):>10} {cell(name, 'step_ms', 'p95'):>12}")
    return "\n".join(lines)


def run_pipeline(args, argv):
    """Inject faults, monitor, benchmark and report: one complete experiment."""
    config = load_experiment(args)
    enter_sandbox(argv, program=(str(ROOT / "main.py"),))
    out = args.out or (Path("results") /
                       datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%SZ"))
    names = ", ".join(s.name for s in config.resolve_scenarios())
    print(f"[1/3] {config.nodes} nodes, scenarios: {names}", flush=True)
    print("[2/3] injecting faults (netem), sampling interfaces, benchmarking "
          f"({config.backend})", flush=True)
    status = run_experiment(config, out)
    print("[3/3] writing reports", flush=True)
    if status["done"]:
        generate(out)
        summary = json.loads((Path(out) / "summary.json").read_text(encoding="utf-8"))
        print(summary_table(summary))
        print(f"report: {Path(out) / 'report.html'}")
    print(f"{status['state']}: {out}")
    for error in status["errors"]:
        print(error, file=sys.stderr)
    return 0 if status["state"] == "completed" else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if is_demo_config(argv):
        print("error: this config is for the original demo; run "
              "python examples/original_demo.py --config FILE.json", file=sys.stderr)
        return 2
    if not argv:
        argv = QUICKSTART
    elif argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["run", *argv]
    # Worker processes and `python -m ddlsim` must find the package from any directory.
    os.environ["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))
    return cli(argv, run=run_pipeline)


if __name__ == "__main__":
    raise SystemExit(main())
