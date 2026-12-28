# DDLSim-Lab execution status

> Historical record. The `main.py` described here now lives in `examples/original_demo.py`.

Last verified: 22 December 2026. The results below cover local CPU runs with
PyTorch DistributedDataParallel (DDP) and the Gloo backend. A worker is a
process on one machine, not a separate physical node.

## Verified local runs

Run against the [`main.py` revision merged in PR #3](https://github.com/ktruby-oss/DDLSim-Lab/commit/25a0f82829c854a7e6d1dae8d553bb489797caa2)
with Python 3.10.12 and PyTorch 2.7.1+cpu. The wrapper and pipeline rows describe
checks of the updated scripts in a local checkout, not a GitHub Actions run.

- **Default `main.py`:** 4 local CPU workers, 10 epochs. All four rank logs
  recorded the same 5 updates and 5 skips.
- **Asymmetric skip regression:** 2 local CPU workers, 6 epochs. Only rank 0
  voted to skip. Both ranks skipped 4 epochs and updated on epochs 3 and 6.
- **Local pipeline, default settings:** 2 local CPU workers, 5 epochs. Both rank
  logs recorded 5 updates and no skips. The pipeline wrote a local report and
  returned exit code 0.

The regression also rejects missing, malformed and invalid configurations before
starting workers. A separate pipeline check with a missing config returned exit
code 2 and wrote a failure report locally.

These checks use synthetic tensors. Rank 0's printed loss is local to that rank.
The delays and skip votes are simulated in Python. The runs do not measure real
packet loss, bare-metal performance or training accuracy. GPU and multi-machine
runs were not verified by these checks.

## Historical logs

The repository's 21 May 2025 [rank 0 log](logs/ddlsim_20250521_164640.log_node0.log)
contains five synthetic-loss entries. The matching
[rank 1 file](logs/ddlsim_20250521_164640.log_node1.log) is empty: the legacy
runner wrote losses only on rank 0. Those files do not establish a 30-node run.

## Reproduce and inspect

```bash
python main.py
python -m unittest discover -s tests -v
bash daily_pipeline.sh
```

Run these commands in an environment with a CPU build of PyTorch that includes
Gloo. By default, `main.py` appends `ddlsim_node<N>.log` in the current directory.
Each pipeline run instead creates a new directory under `logs/` containing
`console.log`, `report.md` and, after configuration succeeds, the effective
settings and rank logs under `workers/`. The pipeline runs only when invoked;
it does not schedule jobs, edit this file, commit changes or push to GitHub.
