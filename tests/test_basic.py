"""Regression tests for the single-machine CPU/Gloo simulator."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
MAIN = REPO / "examples" / "original_demo.py"


def run_main(config_path):
    """Exercise the real CLI and multiprocessing entry point."""
    return subprocess.run(
        [sys.executable, str(MAIN), "--config", str(config_path)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def epoch_numbers(pattern, text):
    """Return epoch numbers from matching log lines."""
    return [int(number) for number in re.findall(pattern, text)]


class TestDDLSimBasic(unittest.TestCase):
    """Verify config errors and agreement across actual Gloo processes."""

    def test_invalid_configs_fail_before_workers_launch(self):
        """Bad files are rejected rather than replaced by defaults."""
        cases = (
            ("missing", None, "No such file"),
            ("malformed", "{bad json", "expected valid JSON"),
            ("array", "[]", "configuration must be a JSON object"),
            ("unknown", '{"epochs_typo": 2}', "unknown setting(s): epochs_typo"),
            ("wrong-type", '{"world_size": true}', "world_size must be a positive integer"),
            ("probability", '{"skip_probability": 1.1}', "skip_probability must be between"),
            ("latency", '{"latency_ms_min": 20, "latency_ms_max": 10}', "latency requires"),
        )
        with tempfile.TemporaryDirectory() as root:
            for name, content, expected in cases:
                with self.subTest(case=name):
                    path = Path(root) / f"{name}.json"
                    if content is not None:
                        path.write_text(content, encoding="utf-8")
                    result = run_main(path)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(expected, result.stderr)
                    self.assertNotIn("Launching", result.stdout)

    def test_one_rank_voting_to_skip_keeps_workers_in_lockstep(self):
        """Both processes agree on skips and still perform later DDP updates."""
        with tempfile.TemporaryDirectory() as root:
            log_dir = Path(root) / "rank-logs"
            config = {
                "world_size": 2,
                "epochs": 6,
                "seed": 42,
                "batch_size": 4,
                "latency_ms_min": 0,
                "latency_ms_max": 0,
                "skip_probability": 0.25,
                "timeout_seconds": 30,
                "log_dir": str(log_dir),
            }
            path = Path(root) / "smoke.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            result = run_main(path)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Launching 2 local CPU worker(s) with Gloo.", result.stdout)
            self.assertIn("Completed 2 training update(s); skipped 4.", result.stdout)
            self.assertRegex(result.stdout, r"Epoch 3: rank 0 local loss \d+\.\d{5}")
            self.assertEqual(len(list(log_dir.glob("ddlsim_node*.log"))), 2)
            for rank, local_votes in enumerate(([1, 2, 4, 5], [])):
                log = (log_dir / f"ddlsim_node{rank}.log").read_text(encoding="utf-8")
                self.assertIn(f"[Rank {rank} INFO]", log)
                self.assertEqual(epoch_numbers(r"Epoch (\d+): simulated local skip vote", log), local_votes)
                self.assertEqual(epoch_numbers(r"Epoch (\d+): update skipped by all ranks", log), [1, 2, 4, 5])
                self.assertEqual(epoch_numbers(r"Epoch (\d+): local loss", log), [3, 6])


if __name__ == "__main__":
    unittest.main()
