"""Original DDLSim-Lab demo, kept for reference.

A single-host CPU demo of PyTorch DistributedDataParallel. The platform with real
network fault injection is started with `python main.py` from the repository root.

The workers train a small model on synthetic tensors. Delays and skipped
updates are simulated in Python; no network packets are dropped or shaped.
Run `python examples/original_demo.py` or pass a JSON object with `--config path/to/config.json`.

Original implementation: Kaitlyn Brishae Truby. License: MIT.
"""

import argparse
import json
import logging
import math
import random
import tempfile
import time
from dataclasses import dataclass, fields
from datetime import timedelta
from pathlib import Path

import torch
import torch.distributed as dist
import torch.multiprocessing as mp
from torch import nn, optim
from torch.nn.parallel import DistributedDataParallel as DDP


@dataclass(frozen=True)
class Config:
    """Settings for one local run. Missing JSON keys use these defaults."""

    world_size: int = 4
    epochs: int = 10
    seed: int = 42
    batch_size: int = 32
    learning_rate: float = 0.001
    latency_ms_min: float = 10.0
    latency_ms_max: float = 250.0
    skip_probability: float = 0.03  # Per rank, before the group vote.
    timeout_seconds: int = 120
    log_dir: str = "."

    def validate(self) -> None:
        """Reject invalid settings before spawning any workers."""
        for name in ("world_size", "epochs", "batch_size", "timeout_seconds"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if type(self.seed) is not int or not 0 <= self.seed < 2**63:
            raise ValueError("seed must be an integer in [0, 2**63)")
        for name in ("learning_rate", "latency_ms_min", "latency_ms_max", "skip_probability"):
            value = getattr(self, name)
            try:
                valid = type(value) in (int, float) and math.isfinite(value)
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError(f"{name} must be a finite number")
        if self.learning_rate <= 0:
            raise ValueError("learning_rate must be greater than zero")
        if not 0 <= self.latency_ms_min <= self.latency_ms_max:
            raise ValueError("latency requires 0 <= latency_ms_min <= latency_ms_max")
        if not 0 <= self.skip_probability <= 1:
            raise ValueError("skip_probability must be between 0 and 1")
        if not isinstance(self.log_dir, str) or not self.log_dir.strip() or "\x00" in self.log_dir:
            raise ValueError("log_dir must be a nonempty path string")
        try:
            timeout = timedelta(seconds=self.timeout_seconds)
        except OverflowError as exc:
            raise ValueError("timeout_seconds is too large") from exc
        if self.latency_ms_max / 1000 >= timeout.total_seconds():
            raise ValueError("latency_ms_max must be shorter than timeout_seconds")


def load_config(path: Path) -> Config:
    """Read a JSON object and reject unrecognized keys instead of ignoring them."""
    with path.open(encoding="utf-8") as source:
        try:
            data = json.load(source)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: expected valid JSON, not YAML ({exc})") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration must be a JSON object")
    unknown = data.keys() - {field.name for field in fields(Config)}
    if unknown:
        raise ValueError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    config = Config(**data)
    config.validate()
    return config


def init_logging(rank: int, log_dir: str) -> None:
    """Write each worker's messages to its own log file (append mode)."""
    logging.basicConfig(
        filename=Path(log_dir) / f"ddlsim_node{rank}.log",
        encoding="utf-8",
        level=logging.INFO,
        format=f"%(asctime)s [Rank {rank} %(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )


def should_skip(epoch: int, config: Config, rng: random.Random) -> bool:
    """Agree to skip this update across all ranks before any DDP forward pass."""
    time.sleep(rng.uniform(config.latency_ms_min, config.latency_ms_max) / 1000)
    local_skip = rng.random() < config.skip_probability
    if local_skip:
        logging.info("Epoch %d: simulated local skip vote", epoch)
    vote = torch.tensor(int(local_skip), dtype=torch.int32, device="cpu")
    dist.all_reduce(vote, op=dist.ReduceOp.MAX)
    return bool(vote.item())


class SimpleModel(nn.Module):
    """Small model for a synthetic training example."""

    def __init__(self) -> None:
        super().__init__()
        self.fc1 = nn.Linear(10, 50)
        self.relu = nn.ReLU()
        self.fc2 = nn.Linear(50, 10)

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        return self.fc2(self.relu(self.fc1(inputs)))


def train_rank(rank: int, config: Config, store_path: str) -> None:
    """Run one local worker and release its process group when done."""
    init_logging(rank, config.log_dir)
    try:
        torch.set_num_threads(1)  # This toy model does not need a thread pool per rank.
        timeout = timedelta(seconds=config.timeout_seconds)
        store = dist.FileStore(store_path, config.world_size)
        store.set_timeout(timeout)
        dist.init_process_group(
            backend="gloo", store=store, rank=rank, world_size=config.world_size, timeout=timeout
        )
        logging.info("Initialized local CPU worker %d of %d", rank, config.world_size)

        torch.manual_seed(config.seed)
        model = DDP(SimpleModel().to("cpu"))
        optimizer = optim.Adam(model.parameters(), lr=config.learning_rate)
        criterion = nn.MSELoss()
        rank_seed = (config.seed + rank) % 2**63
        rng = random.Random(rank_seed)
        data_rng = torch.Generator(device="cpu").manual_seed(rank_seed)
        performed = skipped = 0

        for epoch in range(1, config.epochs + 1):
            if should_skip(epoch, config, rng):
                skipped += 1
                logging.info("Epoch %d: update skipped by all ranks", epoch)
                if rank == 0:
                    print(f"Epoch {epoch}: update skipped by all ranks", flush=True)
                continue

            shape = (config.batch_size, 10)
            inputs = torch.randn(shape, generator=data_rng, device="cpu")
            targets = torch.randn(shape, generator=data_rng, device="cpu")
            optimizer.zero_grad()
            loss = criterion(model(inputs), targets)
            loss.backward()
            optimizer.step()
            performed += 1

            local_loss = loss.item()
            logging.info("Epoch %d: local loss %.5f", epoch, local_loss)
            if rank == 0:
                print(f"Epoch {epoch}: rank 0 local loss {local_loss:.5f}", flush=True)

        summary = f"Completed {performed} training update(s); skipped {skipped}."
        logging.info("%s", summary)
        if rank == 0:
            print(summary, flush=True)
    except Exception:
        logging.exception("Local worker failed")
        raise
    finally:
        if dist.is_initialized():
            dist.destroy_process_group()


def main() -> None:
    """Parse settings and spawn the configured number of local CPU workers."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, metavar="FILE.json", help="optional JSON settings")
    args = parser.parse_args()
    try:
        config = load_config(args.config) if args.config is not None else Config()
        Path(config.log_dir).mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not dist.is_available() or not dist.is_gloo_available():
        parser.error("this run requires a PyTorch build with distributed Gloo support")

    print(f"Launching {config.world_size} local CPU worker(s) with Gloo.", flush=True)
    # A fresh local store avoids a hard-coded rendezvous port or a stale store file.
    with tempfile.TemporaryDirectory(prefix="ddlsim-") as rendezvous:
        store_path = str(Path(rendezvous) / "gloo-store")
        mp.spawn(train_rank, args=(config, store_path), nprocs=config.world_size, join=True)


if __name__ == "__main__":
    main()
