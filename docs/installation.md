# Installation Guide

> **Note:** this page describes the original demo, `examples/original_demo.py`. `python main.py` now starts the platform. For real tc/netem faults, multi-node runs and benchmarks see [platform.md](platform.md).

DDLSim-Lab runs on one machine with local CPU workers. The setup below matches the repository's Ubuntu workflow: Python 3.10 and PyTorch 2.7.1 (CPU) with Gloo. No GPU, MPI, or ZeroMQ is needed. The repository does not include a Dockerfile.

## Clone the repository and install PyTorch

On Linux, with Git and Python 3.10 installed:

```bash
git clone https://github.com/ktruby-oss/DDLSim-Lab.git
cd DDLSim-Lab

python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1
```

If creating the virtual environment fails because `venv` or `ensurepip` is missing, install the `venv` package for your Python 3.10 installation and try again.

PyTorch is the only third-party dependency needed to run the demo. The repository's `requirements.txt` lists additional packages, including `tqdm`, that are not needed for this setup.

Check that your Python environment has Gloo:

```bash
python -c "import torch; print(torch.__version__); print(torch.distributed.is_gloo_available())"
```

The last line should print `True`.

## Run with the defaults

```bash
python examples/original_demo.py
```

This starts four local CPU workers and attempts ten training updates on synthetic data. The program writes per-worker logs to the current directory as `ddlsim_node0.log`, `ddlsim_node1.log`, and so on.

## Run with a JSON configuration

Create a file named `config.json` in the repository root:

```json
{
  "world_size": 2,
  "epochs": 3,
  "skip_probability": 0,
  "log_dir": "logs/quickstart"
}
```

Run it from the same directory:

```bash
python examples/original_demo.py --config config.json
```

This runs two CPU workers and writes their logs to `logs/quickstart/`. Missing keys keep their defaults. The CLI accepts JSON, not YAML. See the [Configuration Reference](configuration.md) for the full list of settings.
