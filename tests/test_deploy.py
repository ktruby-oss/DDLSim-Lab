"""Exporter output, dashboard queries, YAML validity and bare-metal launcher."""

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

from ddlsim.monitor.exporter import make_server, render

REPO = Path(__file__).resolve().parents[1]
DEPLOY = REPO / "deploy"


class ExporterTests(unittest.TestCase):
    def test_metrics_endpoint_and_dashboard_agree(self):
        with tempfile.TemporaryDirectory() as root:
            net_dev = Path(root) / "dev"
            net_dev.write_text("h\nh\n eth0: 100 2 0 0 0 0 0 0 300 4 0 0 0 0 0 0\n")
            (Path(root) / "fixture").mkdir()
            stats = {"median": 1.5, "p95": 2.0, "p99": 3.0}
            (Path(root) / "fixture" / "summary.json").write_text(
                json.dumps({'a"b': {"step_ms": stats, "rtt_ms": stats,
                                    "throughput_mbit_s": stats}}))
            server = make_server("127.0.0.1", 0, root, net_dev)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                body = urlopen(f"http://127.0.0.1:{server.server_port}/metrics").read().decode()
            finally:
                server.shutdown()
                server.server_close()
        self.assertIn('ddlsim_interface_tx_bytes_total{interface="eth0"} 300', body)
        self.assertIn('scenario="a\\"b",metric="step_ms"} 1.5', body)
        dashboard = (DEPLOY / "grafana/provisioning/dashboards/ddlsim.json").read_text()
        for name in set(re.findall(r"ddlsim_(?:interface|result)_\w+", dashboard)):
            self.assertIn(f"\n# TYPE {name} ", "\n" + body)

    @unittest.skipUnless(Path("/proc/net/dev").exists(), "needs Linux /proc")
    def test_render_live_counters(self):
        self.assertIn('interface="lo"', render())


class DeploymentFileTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("yaml"), "needs PyYAML")
    def test_yaml_parses(self):
        import yaml
        files = [p for p in DEPLOY.rglob("*.y*ml") if "templates" not in p.parts]
        self.assertGreaterEqual(len(files), 5)
        for path in files:
            with self.subTest(path=path.name):
                self.assertTrue(yaml.safe_load(path.read_text(encoding="utf-8")))

    def test_bare_metal_dry_run_and_script_syntax(self):
        result = subprocess.run(
            [sys.executable, str(DEPLOY / "bare-metal/launch.py"),
             str(DEPLOY / "bare-metal/hosts.example.json"), "--dry-run"],
            capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("RANK=1 WORLD_SIZE=2", result.stdout)
        subprocess.run(["bash", "-n", str(DEPLOY / "bare-metal/setup.sh")], check=True)


if __name__ == "__main__":
    unittest.main()
