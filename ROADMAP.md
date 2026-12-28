# DDLSim-Lab Roadmap

DDLSim-Lab has been developed since 2025.

## Starting point (analysis of commit f4c6c32)

| Component | Current state |
| --- | --- |
| `examples/original_demo.py` (was `main.py`) | PyTorch DDP (Gloo) on local CPU processes, synthetic data. Latency is a Python `sleep`, "loss" is a skipped update. No packets are shaped or dropped. |
| `auto_run_ddlsim.py`, `daily_pipeline.sh` | Wrappers that run the demo and keep per-run logs. |
| `tests/test_basic.py` | 2 end-to-end tests (config validation, skip agreement across ranks). Both pass. |
| `configs/edge_cloud_hybrid.yaml` | A design sketch (bare metal, GPUs, 62 nodes). The demo reads JSON only and rejects it. |
| `requirements.txt` | Lists many packages the code never imports (mpi4py, grpc, kubernetes, ...). |
| `logs/` | Historical May 2025 loss logs, tracked although `.gitignore` excludes `logs/`. |
| Public text | README describes bare metal, Kubernetes, Prometheus/Grafana and a security range that are not in the code. |

### Missing for a network experimentation platform

Real fault injection, safety/restore logic, traffic measurement, multi-node
execution, benchmarks, raw data and published results, analysis, UI, packaging.

## Design

- `main.py` is the platform entry point; the original demo moved to `examples/original_demo.py`.
- New code lives in the `ddlsim/` package: `netem/`, `monitor/`, `cluster/`,
  `bench/`, `analysis/`, `web/`, `cli.py`.
- Standard library first. PyTorch only for DDP workloads, Matplotlib only for charts.
- Network changes go through one guarded controller: explicit interface
  allow-list, default-route interface refused, dry run, state snapshot,
  restore on exit/signal, crash journal.
- Development nodes are Linux network namespaces joined by veth links. They give
  real kernel netem on one machine without touching the host network.

## Phases

| # | Phase | Exit criterion |
| --- | --- | --- |
| 1 | Analysis and roadmap | This document |
| 2 | tc/netem fault injection, scenarios, Python API, restore | Tests on a real kernel qdisc |
| 3 | Monitoring: interface counters, RTT probe, XDP collector with fallback | Fallback measured; XDP attached on a capable kernel |
| 4 | Distributed experiments: namespace nodes, Docker Compose, agents | DDP across 2+ network nodes |
| 5 | Benchmarks: baseline, latency, loss, bandwidth, combined | Raw data for all five |
| 6 | Statistics (mean, median, P95, P99), charts, CSV/JSON/Markdown/HTML reports | Reports regenerate from raw data |
| 7 | CLI and web dashboard | Create, start, stop, watch, compare, download |
| 8 | Test suite with mocks for hosts without root or eBPF | CI green |
| 9 | Documentation | Install, run, reproduce, results, limits |
| 10 | Packaging, Dockerfile, CI, examples | Clean checkout reproduces v1 |

## Releases

- **v1:** phases 1 to 10, results measured on single-host emulated links.
- **Next releases:** multi-machine and multi-node Kubernetes runs, GPU workloads, larger topologies on dedicated hardware.
