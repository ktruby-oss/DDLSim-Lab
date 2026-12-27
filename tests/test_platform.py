"""Analysis, configuration, coordinator, CLI and dashboard tests."""

import http.client
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from ddlsim.analysis.report import compare, generate
from ddlsim.analysis.stats import summarize
from ddlsim.bench.runner import ExperimentConfig
from ddlsim.cluster.nodes import Coordinator, DockerNode, SshNode
from ddlsim.web.server import App, make_handler

try:
    from sandbox import AVAILABLE, REASON
except ImportError:
    from tests.sandbox import AVAILABLE, REASON

REPO = Path(__file__).resolve().parents[1]
TORCH = importlib.util.find_spec("torch") is not None


def fake_run(root, name, rtt):
    """A tiny hand-written run directory (test fixture, not a measurement)."""
    run = Path(root) / name
    rep = run / "raw" / "baseline" / "rep1"
    rep.mkdir(parents=True)
    (run / "config.json").write_text(json.dumps({
        "name": "<fixture>", "nodes": 2, "repetitions": 1, "seed": 1,
        "scenarios": [{"name": "baseline", "steps": [{"duration_s": 0, "conditions": {}}]}]}))
    (run / "status.json").write_text('{"state": "completed"}')
    (rep / "ping.json").write_text(json.dumps({
        "loss_pct": 0, "jitter_ms": 0, "replies": [{"time": 1.0, "rtt_ms": rtt}]}))
    return run


class AnalysisTests(unittest.TestCase):
    def test_percentiles(self):
        result = summarize(range(1, 101))
        self.assertEqual(result["median"], 50.5)
        self.assertAlmostEqual(result["p95"], 95.05)
        self.assertAlmostEqual(result["p99"], 99.01)
        self.assertIsNone(summarize([])["mean"])

    def test_reports_rebuild_from_raw_and_escape_html(self):
        with tempfile.TemporaryDirectory() as root:
            a, b = fake_run(root, "a", 10.0), fake_run(root, "b", 15.0)
            generate(a)
            first = (a / "summary.csv").read_text()
            generate(a)
            self.assertEqual((a / "summary.csv").read_text(), first)
            self.assertNotIn("<fixture>", (a / "report.html").read_text())
            row = next(r for r in compare(a, b) if r["metric"] == "rtt_ms")
            self.assertEqual(row["change_pct"], 50)


class ErrorHandlingTests(unittest.TestCase):
    def test_bad_experiment_configs(self):
        for bad in ({"nodes": 1}, {"repetitions": 0}, {"unknown": 1}, {"scenarios": []},
                    {"scenarios": ["nope"]}, {"scenarios": ["baseline", "baseline"]},
                    {"sample_interval": 0}, []):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ExperimentConfig.from_dict(bad)

    def test_remote_node_commands(self):
        self.assertEqual(DockerNode("n", "a").wrap(["x"], {"R": 1}),
                         ["docker", "exec", "-e", "R=1", "n", "x"])
        self.assertIn("env 'A=b c' x", SshNode("n", "h").wrap(["x"], {"A": "b c"})[-1])
        with self.assertRaises(ValueError):
            SshNode("n", "-oProxyCommand=x").wrap(["x"])

    def test_cli_rejects_missing_config(self):
        result = subprocess.run([sys.executable, "-m", "ddlsim", "run", "--config", "missing"],
                                cwd=REPO, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2, result.stderr)


class LocalNode:
    """Mock node: runs the job as a plain local process."""

    address = "127.0.0.1"

    def __init__(self, name):
        self.name = name

    def popen(self, argv, env=None, **kwargs):
        return subprocess.Popen(argv, **kwargs)


class CoordinatorTests(unittest.TestCase):
    def test_collects_results_and_stops_peers_after_failure(self):
        nodes = [LocalNode("a"), LocalNode("b")]
        good = Coordinator(nodes)
        good.run(lambda rank, node: ([sys.executable, "-c", f"print('{{\"rank\": {rank}}}')"], {}))
        self.assertTrue(good.succeeded)
        self.assertEqual(good.status["b"]["result"], {"rank": 1})
        codes = ["raise SystemExit(3)", "import time; time.sleep(30)"]
        bad = Coordinator(nodes)
        bad.run(lambda rank, node: ([sys.executable, "-c", codes[rank]], {}))
        self.assertEqual([s["state"] for s in bad.status.values()], ["failed", "stopped"])

    def test_timeout(self):
        coordinator = Coordinator([LocalNode("a")])
        coordinator.run(lambda *_: ([sys.executable, "-c", "import time; time.sleep(9)"], {}), 0.3)
        self.assertEqual(coordinator.status["a"]["state"], "timeout")


class DashboardTests(unittest.TestCase):
    def test_token_host_and_path_checks(self):
        with tempfile.TemporaryDirectory() as root:
            fake_run(root, "a", 1.0)
            app = App(root)
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def request(method, path, headers=None, body=None):
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
                connection.request(method, path, body, headers or {})
                response = connection.getresponse()
                return response.status, response.read()

            try:
                self.assertIn(app.token.encode(), request("GET", "/")[1])
                self.assertEqual(request("GET", "/api/runs")[0], 200)
                self.assertEqual(request("GET", "/api/runs/../summary")[0], 404)
                self.assertEqual(request("GET", "/", {"Host": "evil.example"})[0], 403)
                self.assertEqual(request("POST", "/api/runs", body="{}")[0], 403)
                self.assertEqual(request("POST", "/api/runs", {"X-DDLSim-Token": app.token},
                                         '{"nodes": 99}')[0], 400)
            finally:
                server.shutdown()
                server.server_close()


@unittest.skipUnless(AVAILABLE and TORCH, f"{REASON}; also needs torch")
class DistributedExecutionTests(unittest.TestCase):
    """End to end: DDP across two network nodes, then report generation."""

    def test_ddp_runs_across_two_nodes(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "run"
            config = Path(root) / "c.json"
            config.write_text(json.dumps({
                "scenarios": ["baseline", "high_latency"], "repetitions": 1, "ping_count": 10,
                "throughput_seconds": 1, "steps": 3, "hidden": 64}))
            result = subprocess.run(
                [sys.executable, "-m", "ddlsim", "run", "--config", str(config), "--out",
                 str(out)], cwd=REPO, capture_output=True, text=True, timeout=200, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads((out / "summary.json").read_text())
            self.assertEqual(data["baseline"]["step_ms"]["count"], 3)
            # Benchmark validation: injected delay must be visible in the measurements.
            self.assertGreater(data["high_latency"]["rtt_ms"]["median"], 99)
            self.assertGreater(data["high_latency"]["step_ms"]["median"],
                               data["baseline"]["step_ms"]["median"] + 90)


if __name__ == "__main__":
    unittest.main()
