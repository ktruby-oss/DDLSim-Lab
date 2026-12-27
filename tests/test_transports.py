"""Real two-rank runs over ZeroMQ and MPI."""

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from sandbox import AVAILABLE, REASON
except ImportError:
    from tests.sandbox import AVAILABLE, REASON

REPO = Path(__file__).resolve().parents[1]
WORKLOAD = [sys.executable, "-m", "ddlsim.bench.ddp_workload", "--steps", "3", "--hidden", "32"]


def have(*modules):
    return all(importlib.util.find_spec(m) is not None for m in modules)


def result(text, rank):
    rows = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    return next(r for r in rows if r["rank"] == rank)


@unittest.skipUnless(have("torch", "zmq"), "needs torch and pyzmq")
class ZmqTests(unittest.TestCase):
    def test_two_ranks(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        processes = [subprocess.Popen(
            WORKLOAD + ["--backend", "zmq"], cwd=REPO, stdout=subprocess.PIPE, text=True,
            env=dict(os.environ, RANK=str(rank), WORLD_SIZE="2", MASTER_ADDR="127.0.0.1",
                     MASTER_PORT=str(port))) for rank in (0, 1)]
        outputs = [p.communicate(timeout=120)[0] for p in processes]
        self.assertEqual([p.returncode for p in processes], [0, 0])
        for rank, text in enumerate(outputs):
            self.assertEqual(len(result(text, rank)["step_ms"]), 3)

    @unittest.skipUnless(AVAILABLE, REASON)
    def test_delay_is_visible_across_nodes(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "run"
            done = subprocess.run(
                [sys.executable, "-m", "ddlsim", "run", "--backend", "zmq", "--scenario",
                 "high_latency", "--repetitions", "1", "--steps", "3", "--out", str(out)],
                cwd=REPO, capture_output=True, text=True, timeout=200, check=False)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            data = json.loads((out / "summary.json").read_text())
            self.assertGreater(data["high_latency"]["step_ms"]["median"], 90)


@unittest.skipUnless(have("torch", "mpi4py") and shutil.which("mpiexec"),
                     "needs torch, mpi4py and mpiexec")
class MpiTests(unittest.TestCase):
    def test_two_ranks_average(self):
        code = ("import torch\n"
                "from ddlsim.bench.transports import MpiTransport\n"
                "t = MpiTransport(); x = torch.full((4,), float(t.rank))\n"
                "assert t.average(x).tolist() == [0.5] * 4, x\n")
        for command in ([sys.executable, "-c", code], WORKLOAD + ["--backend", "mpi"]):
            done = subprocess.run(["mpiexec", "-n", "2", *command], cwd=REPO, capture_output=True,
                                  text=True, timeout=120, check=False,
                                  env=dict(os.environ, OMPI_MCA_rmaps_base_oversubscribe="1"))
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
