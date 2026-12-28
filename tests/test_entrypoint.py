"""main.py is the platform entry point."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_platform import AVAILABLE, REASON, TORCH

MAIN = Path(__file__).resolve().parents[1] / "main.py"


def run_main(*args, cwd):
    return subprocess.run([sys.executable, str(MAIN), *args], cwd=cwd, capture_output=True,
                          text=True, timeout=240, check=False)


class EntryPointTests(unittest.TestCase):
    def test_commands_reach_the_platform(self):
        with tempfile.TemporaryDirectory() as root:
            result = run_main("scenarios", cwd=root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("high_latency", result.stdout)

    def test_demo_config_points_to_the_demo(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "old.json"
            config.write_text(json.dumps({"world_size": 2}), encoding="utf-8")
            result = run_main("--config", str(config), cwd=root)
            self.assertEqual(result.returncode, 2)
            self.assertIn("examples/original_demo.py", result.stderr)

    @unittest.skipUnless(AVAILABLE and TORCH, f"{REASON}; also needs torch")
    def test_no_arguments_runs_a_real_experiment(self):
        # Run from another directory to check the sandbox re-exec still finds ddlsim.
        with tempfile.TemporaryDirectory() as root:
            result = run_main(cwd=root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            summary = next(Path(root).glob("results/run-*/summary.json"))
            data = json.loads(summary.read_text())
            self.assertGreater(data["high_latency"]["rtt_ms"]["median"], 99)
            for stage in ("[1/3]", "[2/3]", "[3/3]", "step ms", "report.html"):
                self.assertIn(stage, result.stdout)


if __name__ == "__main__":
    unittest.main()
