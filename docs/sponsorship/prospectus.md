# Sponsor prospectus: DDLSim-Lab

Prepared for: [company] | Contact: [name, email] | Date: [date]

## The project

DDLSim-Lab is an open-source platform, developed since 2025, that measures how network
faults affect distributed training. It injects faults with Linux tc/netem, runs
PyTorch DDP across isolated nodes, and reports from raw data.

## Evidence

- Code and CI: https://github.com/ktruby-oss/DDLSim-Lab (tests for netem, XDP attach,
  two containers, a Helm chart on kind, and the Prometheus/Grafana stack)
- Measurements: [v1 results](../results-v1.md). For example, the median training step
  went from 2.33 ms (baseline) to 203 ms with 50 ms delay per node.
- Project record: https://doi.org/10.5281/zenodo.19311889

v1 was measured on two emulated nodes on a single CPU. Support is what takes it to
physical multi-machine experiments.

## What we need

| Resource | Amount | Used for |
| --- | --- | --- |
| Cloud credits | [amount and period] | Multi-node Kubernetes and repeated benchmark runs |
| Bare-metal servers | [at least 2, specification] | Real links between hosts, XDP on physical cards |
| GPUs | [type and hours] | Larger models and realistic gradient sizes |
| Grant funding | [amount] | Research and maintenance time |

## What you get

- Your logo in [SPONSORS.md](../../SPONSORS.md)
- A mention in reports that use your resources
- Acknowledgement in publications that result from the sponsored work
- Open access to all code, raw data and results

## Next step

[Proposed call or trial period]
