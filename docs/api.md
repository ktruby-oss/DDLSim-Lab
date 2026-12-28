# DDLSim-Lab API reference

> **Note:** this page describes the original demo, `examples/original_demo.py`. `python main.py` now starts the platform. For real tc/netem faults, multi-node runs and benchmarks see [platform.md](platform.md).

DDLSim-Lab runs PyTorch DistributedDataParallel (DDP) with the Gloo backend on a single machine. It spawns local CPU worker processes and trains a small model on synthetic tensors. Delays and skipped training updates are simulated in Python. It does not shape or drop packets, emulate network links, or launch workers on other machines or GPUs.

## Command line

Run from the repository root with a PyTorch build that includes distributed Gloo support:

```bash
python examples/original_demo.py
python examples/original_demo.py --config FILE.json
```

Omit `--config` to use all defaults. A config file must contain a UTF-8 JSON object, not YAML. You can specify just the settings you want to change. Unknown keys and invalid values are rejected before workers start.

## JSON configuration

| Key | JSON type | Default | Meaning and constraints |
| --- | --- | --- | --- |
| `world_size` | Integer | `4` | Number of local CPU worker processes. Must be at least 1. |
| `epochs` | Integer | `10` | Number of loop iterations per worker. Each iteration attempts one training update. Must be at least 1. |
| `seed` | Integer | `42` | Base seed for model initialization and the per-rank random generators. Must satisfy `0 <= seed < 2**63`. |
| `batch_size` | Integer | `32` | Number of synthetic input and target rows per rank per update. Must be at least 1. |
| `learning_rate` | Number | `0.001` | Adam learning rate. Must be finite and greater than 0. |
| `latency_ms_min` | Number | `10.0` | Lower bound for each rank's simulated delay, in milliseconds. Must be finite and nonnegative. |
| `latency_ms_max` | Number | `250.0` | Upper bound for the simulated delay, in milliseconds. Must be finite, at least `latency_ms_min`, and strictly less than `timeout_seconds * 1000`. |
| `skip_probability` | Number | `0.03` | Probability that one rank votes to skip an update, not the probability for the group as a whole. Must be finite and between 0 and 1, inclusive. |
| `timeout_seconds` | Integer | `120` | Timeout in seconds for the `FileStore` and process group. Must be at least 1 and fit in Python's `timedelta`. |
| `log_dir` | String | `"."` | Directory for per-rank logs. Relative paths are resolved from the working directory, not from the JSON file. The path must not be empty or whitespace-only and cannot contain a NUL character. The CLI creates the directory and any missing parents. |

A `Number` may be an integer or a decimal value. JSON booleans are not accepted for numeric fields.

Example `local.json` with two workers, three updates, and no simulated delay or skips:

```json
{
  "world_size": 2,
  "epochs": 3,
  "latency_ms_min": 0,
  "latency_ms_max": 0,
  "skip_probability": 0,
  "log_dir": "logs"
}
```

Run it with `python examples/original_demo.py --config local.json`.

## Python implementation

The definitions below are in [`examples/original_demo.py`](../examples/original_demo.py). The CLI is the entry point for running the demo. The worker helpers rely on the local process group; they are not a standalone network API.

| Definition | Behavior |
| --- | --- |
| `Config` | Frozen dataclass with the fields above. `Config.validate() -> None` checks the settings and raises `ValueError` for invalid values. Calling `Config(...)` directly does not run validation. |
| `load_config(path: Path) -> Config` | Reads a UTF-8 JSON object, rejects unknown keys, fills in omitted defaults, validates the result, and returns it. |
| `init_logging(rank: int, log_dir: str) -> None` | Sets up UTF-8, INFO-level logging for that worker in `ddlsim_node{rank}.log`, in append mode. The directory must already exist. |
| `should_skip(epoch: int, config: Config, rng: random.Random) -> bool` | With a process group initialized, sleeps for a uniformly sampled delay in the configured range, then draws a local skip vote. An all-reduce with `MAX` turns the votes into one decision shared by every rank. If any rank votes to skip, all ranks skip the update before the DDP forward pass. |
| `SimpleModel()` | A `torch.nn.Module` with `Linear(10, 50)`, ReLU, and `Linear(50, 10)`. Its `forward(inputs: torch.Tensor) -> torch.Tensor` maps a batch of 10-feature rows to a batch of 10-value rows. |
| `train_rank(rank: int, config: Config, store_path: str) -> None` | Runs one CPU worker. It initializes logging and a Gloo process group using a `FileStore`, wraps the model in DDP, and uses Adam and mean squared error loss. In each iteration that is not skipped, it draws fresh synthetic inputs and targets of shape `(batch_size, 10)` and performs one optimizer step. It destroys the process group on exit if initialized. |
| `main() -> None` | Parses arguments, loads the configuration or uses defaults, creates the log directory, checks for distributed Gloo support, and starts and joins the workers. It uses a fresh rendezvous file path inside a temporary directory for each run. |

## Output

Each rank logs its own loss on a completed update, skipped updates, and its final counts in `ddlsim_node{rank}.log` (for example, `ddlsim_node0.log`). Rank 0 also prints update results and final counts to stdout. The displayed loss is rank 0's local loss, not an average across ranks.

## Python API (`ddlsim`)

```python
from ddlsim.netem import NetemController, NetworkConditions, ScenarioRunner, load_scenario

controller = NetemController("eth1", allowed=["eth1"])
with controller:                                   # restores on exit
    controller.apply(NetworkConditions(latency_ms=40, loss_pct=1))

runner = ScenarioRunner(load_scenario("combined"), [controller]).start()
runner.stop()                                      # stops and restores
```

The dashboard HTTP API: `GET /api/scenarios`, `GET /api/runs`, `POST /api/runs`,
`POST /api/runs/<id>/stop`, `GET /api/runs/<id>/{live,summary,report.html,...}`,
`GET /api/compare/<a>/<b>`. POST requests need the per-start `X-DDLSim-Token`.
