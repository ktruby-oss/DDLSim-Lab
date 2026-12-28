# Configuration Reference

> **Note:** this page describes the original demo, `examples/original_demo.py`. `python main.py` now starts the platform. For real tc/netem faults, multi-node runs and benchmarks see [platform.md](platform.md).

DDLSim-Lab runs local CPU workers on one machine using PyTorch DistributedDataParallel with Gloo. It reads an optional UTF-8 JSON configuration file. The file must contain a single, flat JSON object. YAML, backend selection (including MPI and ZeroMQ), and packet-loss settings are not supported.

## Run with defaults or a JSON file

From the repository root:

```sh
python examples/original_demo.py  # Use all defaults
python examples/original_demo.py --config config.json # Override the keys in this file
```

Omitted keys keep their defaults. An empty JSON object (`{}`) uses the same settings as running without `--config`.

## Supported settings

| Key | Type | Default | Valid values and behavior |
| --- | --- | --- | --- |
| `world_size` | Integer | `4` | At least `1`. Number of local CPU worker processes. |
| `epochs` | Integer | `10` | At least `1`. Number of update attempts; any attempt can be skipped. |
| `seed` | Integer | `42` | From `0` through `9223372036854775807` (`2^63 - 1`). Seeds model initialization and is the base seed for each worker's synthetic data and simulated behavior. |
| `batch_size` | Integer | `32` | At least `1`. Number of synthetic examples per worker for each update that runs. |
| `learning_rate` | Number | `0.001` | Finite and greater than `0`. Learning rate for Adam. |
| `latency_ms_min` | Number | `10.0` | Finite and at least `0`. Lower bound of the simulated delay in milliseconds; must not exceed `latency_ms_max`. |
| `latency_ms_max` | Number | `250.0` | Finite and at least `latency_ms_min`. Upper bound in milliseconds; `latency_ms_max / 1000` must be strictly less than `timeout_seconds`. |
| `skip_probability` | Number | `0.03` | Finite, from `0` to `1` inclusive. Probability that an individual worker votes to skip the update. |
| `timeout_seconds` | Integer | `120` | At least `1` and small enough to fit in a Python `datetime.timedelta`. Timeout in seconds for both the Gloo process group and its file store. |
| `log_dir` | String | `"."` | A path with at least one non-whitespace character and no NUL character. Relative paths are resolved from the working directory, not the config file's directory. |

Use whole-number literals such as `4`, not `4.0`, for integer settings. Number settings accept integers and decimals, but not `NaN` or infinity. Strings, booleans, and `null` are not accepted in numeric fields.

Workers draw a uniform delay between the latency bounds and sleep in Python before each skip vote. Set both bounds to `0` for zero configured delay, or to the same value for a fixed delay. If any worker votes to skip, all workers skip that training update. Set `skip_probability` to `0` to disable simulated skips, or `1` to skip every update. These settings do not shape or drop network packets.

The program creates the log directory and any missing parent directories before launching workers. Each worker appends to its own `ddlsim_node<rank>.log` file. By default, the logs go in the current working directory.

## Example: two local workers

Save this as `config.json` and run `python examples/original_demo.py --config config.json`:

```json
{
  "world_size": 2,
  "epochs": 5,
  "seed": 42,
  "batch_size": 16,
  "learning_rate": 0.001,
  "latency_ms_min": 0,
  "latency_ms_max": 25,
  "skip_probability": 0,
  "timeout_seconds": 30,
  "log_dir": "logs/example"
}
```

## Invalid configurations

An unreadable config file, malformed JSON, a top-level value other than an object, unknown keys, or invalid values produce a command-line error before any workers start. Unknown keys are reported, not ignored. If the program cannot create `log_dir`, it also exits before launching workers. These errors print usage and an error message to standard error and exit with status `2`.

For example, `{"network_backend": "mpi"}` fails with `unknown setting(s): network_backend`. `{"latency_ms_max": 1000, "timeout_seconds": 1}` fails because the maximum simulated delay equals the timeout rather than being shorter.
