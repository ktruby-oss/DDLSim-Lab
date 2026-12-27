"""Run one job on several nodes, track each node's state and collect its result.

A node is anything with ``name``, ``address`` and ``popen(argv, env, **kwargs)``:
a network namespace (NetnsNode), a Docker container or an SSH host.
"""

import json
import shlex
import subprocess
import tempfile
import time
from pathlib import Path


class DockerNode:
    def __init__(self, name, address, container=None):
        self.name, self.address, self.container = name, address, container or name

    def wrap(self, argv, env=None):
        options = [part for k, v in (env or {}).items() for part in ("-e", f"{k}={v}")]
        return ["docker", "exec", *options, self.container, *argv]

    def popen(self, argv, env=None, **kwargs):
        return subprocess.Popen(self.wrap(argv, env), **kwargs)


class SshNode:
    def __init__(self, name, address, target=None, workdir="DDLSim-Lab"):
        self.name, self.address = name, address
        self.target, self.workdir = target or address, workdir

    def wrap(self, argv, env=None):
        if self.target.startswith("-"):
            raise ValueError("invalid SSH target")
        assignments = [f"{k}={v}" for k, v in (env or {}).items()]
        remote = f"cd {shlex.quote(self.workdir)} && " + shlex.join(["env", *assignments, *argv])
        return ["ssh", "-o", "BatchMode=yes", self.target, remote]

    def popen(self, argv, env=None, **kwargs):
        return subprocess.Popen(self.wrap(argv, env), **kwargs)


def last_json_line(text):
    for line in reversed(text.splitlines()):
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return None


class Coordinator:
    """Start a job on every node; if one fails or times out, stop the rest."""

    def __init__(self, nodes, status_path=None):
        self.nodes = list(nodes)
        self.status_path = Path(status_path) if status_path else None
        self.status = {n.name: {"state": "idle", "address": n.address} for n in self.nodes}

    def _save(self):
        if self.status_path:
            self.status_path.write_text(json.dumps(self.status, indent=2), encoding="utf-8")

    def run(self, job, timeout=300):
        """``job(rank, node)`` returns (argv, env). Returns the status of every node."""
        processes = []
        try:
            for rank, node in enumerate(self.nodes):
                argv, env = job(rank, node)
                out, err = tempfile.TemporaryFile("w+"), tempfile.TemporaryFile("w+")
                processes.append((node, node.popen(argv, env, stdout=out, stderr=err), out, err))
                self.status[node.name].update(state="running", started=time.time())
            self._save()
            deadline = time.monotonic() + timeout
            while any(p.poll() is None for _, p, _, _ in processes):
                if any(p.poll() not in (None, 0) for _, p, _, _ in processes):
                    break
                if time.monotonic() > deadline:
                    for node, process, _, _ in processes:
                        if process.poll() is None:
                            self.status[node.name]["state"] = "timeout"
                    break
                time.sleep(0.05)
        finally:
            for node, process, out, err in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                    if self.status[node.name]["state"] == "running":
                        self.status[node.name]["state"] = "stopped"
                elif self.status[node.name]["state"] == "running":
                    self.status[node.name]["state"] = (
                        "completed" if process.returncode == 0 else "failed")
                out.seek(0)
                err.seek(0)
                self.status[node.name].update(
                    returncode=process.returncode, finished=time.time(),
                    result=last_json_line(out.read()), stderr_tail=err.read()[-2000:])
                out.close()
                err.close()
            self._save()
        return self.status

    @property
    def succeeded(self):
        return all(s["state"] == "completed" for s in self.status.values())
