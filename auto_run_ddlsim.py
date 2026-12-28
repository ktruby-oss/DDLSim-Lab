"""Run the original demo with a fresh local output directory and save its settings."""

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from examples.original_demo import Config, load_config

ROOT = Path(__file__).resolve().parent


def main() -> int:
    """Use the demo itself instead of maintaining a second training loop."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="JSON settings for the original demo")
    parser.add_argument("--run-dir", type=Path, help="new output directory; it must not exist")
    args = parser.parse_args()

    try:
        config = (
            load_config(args.config)
            if args.config is not None
            else Config(world_size=2, epochs=5, skip_probability=0)
        )
        if args.run_dir is None:
            log_root = ROOT / "logs"
            log_root.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            run_dir = Path(tempfile.mkdtemp(prefix=f"run-{stamp}-", dir=log_root))
        else:
            run_dir = args.run_dir.resolve()
            run_dir.mkdir(parents=True, exist_ok=False)

        # Each automation run gets its own logs, even if input JSON sets log_dir.
        settings = replace(config, log_dir=str(run_dir))
        settings.validate()
        snapshot = run_dir / "config.json"
        snapshot.write_text(json.dumps(asdict(settings), indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(f"Run directory: {run_dir}", flush=True)
    return subprocess.run(
        [sys.executable, str(ROOT / "examples" / "original_demo.py"), "--config", str(snapshot)], check=False
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
