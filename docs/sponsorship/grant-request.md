# Grant request: DDLSim-Lab

Funder: [name] | Programme: [name] | Applicant: [name, affiliation if any] | Date: [date]

## Summary

We request [resources or amount] for [duration] to measure how network conditions
affect distributed training on physical multi-machine hardware, using DDLSim-Lab, an
open-source platform developed since 2025.

## Research goal

Quantify how latency, jitter, loss, bandwidth limits and outages, alone and combined,
change step time, goodput and tail latency of distributed training, and how well
single-host emulation predicts multi-machine behaviour.

## Methodology

1. Controlled fault injection with tc/netem on dedicated test interfaces.
2. The same scenarios on emulated nodes, then on physical machines and Kubernetes.
3. At least [N] repetitions per scenario, with raw data, environment and seeds saved.
4. Mean, median, P95 and P99, compared with a fault-free baseline.

## Results so far

Single-host emulated v1 data ([full results](../results-v1.md)):

| Scenario | Median DDP step (ms) | P95 (ms) |
| --- | --- | --- |
| baseline | 2.33 | 4.24 |
| 2% loss | 3.07 | 131 |
| 20 Mbit/s | 148 | 153 |
| 50 ms per node | 203 | 205 |
| combined | 1535 | 2174 |

## Requested resources

| Item | Quantity | Unit cost | Total | Justification |
| --- | --- | --- | --- | --- |
| Bare-metal servers | [ ] | [ ] | [ ] | Physical multi-machine runs |
| GPU hours | [ ] | [ ] | [ ] | Larger models |
| Cloud credits | [ ] | [ ] | [ ] | Kubernetes experiments |
| Research time | [ ] | [ ] | [ ] | Experiments, analysis, maintenance |

## Scientific impact

Open, rebuildable data on network effects in distributed training, and a tool that
other researchers and students can run on one Linux machine.

## Timeline and outputs

| Month | Output |
| --- | --- |
| [1-2] | Multi-machine validation and public data set |
| [3-4] | GPU and Kubernetes experiments |
| [5-6] | Technical report and release |
