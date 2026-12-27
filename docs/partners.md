# Partner with DDLSim-Lab

For contributors, research institutions, companies and investors.

## The project

An open-source platform, developed since 2025, that measures how network faults affect
distributed training: real tc/netem faults, PyTorch DDP across isolated nodes,
monitoring, and reports built from raw data.

## What you can check today

- [CI runs](https://github.com/ktruby-oss/DDLSim-Lab/actions): netem, XDP attach,
  two containers, a Helm chart on kind, Prometheus and Grafana
- [v1 results](results-v1.md): measured on two emulated nodes on one CPU
- [Dataset record](https://doi.org/10.5281/zenodo.19311889)

## Where to join

| You are | How you can help | What you get |
| --- | --- | --- |
| Developer or student | Scenarios, topologies, tests, docs ([Contributing](../CONTRIBUTING.md)) | Credit for your work |
| Researcher or lab | Joint experiments, testbed time, peer review | Open data and collaboration on publications |
| Company | Cloud credits, bare-metal servers, GPUs | Logo and mention ([Sponsors](../SPONSORS.md)) |
| Investor or funder | Grants or funding for the roadmap | Acknowledgement and progress reports |

## What we need next

Physical multi-machine runs, multi-node Kubernetes, GPU workloads and XDP
measurements on real network cards. See the [Roadmap](../ROADMAP.md).
