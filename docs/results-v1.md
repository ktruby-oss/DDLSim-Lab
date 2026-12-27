# v1 results

v1 measurements. DDLSim-Lab has been developed since 2025. Full tables and charts:
[results/v1/report.md](../results/v1/report.md). Raw data: `results/v1/raw/`.

## Setup

Two nodes (Linux network namespaces joined by veth and a bridge) on one virtual
machine with 1 CPU, kernel 7.3.4, Python 3.10.12, PyTorch 2.7.1+cpu. netem on each
node's egress. 3 repetitions per scenario, seed 42. Model gradients: 340 kB,
30 measured DDP steps per repetition. Configuration: `configs/v1_benchmark.json`.

## Headline medians

| Scenario | RTT (ms) | Ping loss (%) | TCP goodput (Mbit/s) | DDP step (ms) | DDP step P95 (ms) |
| --- | --- | --- | --- | --- | --- |
| baseline | 0.059 | 0 | 6873 | 2.33 | 4.24 |
| high_latency (50 ms per node) | 100 | 0 | 16.8 | 203 | 205 |
| packet_loss (2% per node) | 0.051 | 5.5 | 97.0 | 3.07 | 131 |
| limited_bandwidth (20 Mbit/s) | 0.141 | 0 | 19.1 | 148 | 153 |
| combined (30 ms, 5 ms jitter, 1% loss, 50 Mbit/s) | 60 | 2 | 1.99 | 1535 | 2174 |

In `outage_recovery` a 2 s link cut inside an 8 s window lost 20 of 80 pings in each
of the 3 repetitions, and replies resumed after restore.

## What the data shows

- Latency adds directly to every training step: about 200 ms per step with 100 ms RTT.
- 2% loss barely moves the median step but raises P95 from about 4 ms to 131 ms.
- Combined faults are far worse than any single one tested: a 1535 ms median step.

## XDP validation

On a GitHub Actions `ubuntu-24.04` runner, as root, the XDP program was attached to a
node interface and counted the ICMP packets sent to it (test `test_attach_counts_icmp`,
passed in [this CI run](https://github.com/ktruby-oss/DDLSim-Lab/actions/runs/52183409176)).
This is a functional check. The benchmark tables above use kernel interface counters.

## Container validation

DDP across two Docker containers with 20 ms netem delay completed successfully in
[this CI run](https://github.com/ktruby-oss/DDLSim-Lab/actions/runs/52183641181).
This is a functional check on one host; its timings are not part of the tables above.

## Reproduce

```bash
python -m ddlsim run --config configs/v1_benchmark.json --out results/reproduce
python -m ddlsim compare results/v1 results/reproduce
python -m ddlsim report results/v1      # rebuild tables and charts from raw data
```

Expect different absolute numbers on other hardware. Loss is random, so loss
scenarios vary between runs. `environment.json` records `base_commit` f4c6c32, the
repository head when the run started; the platform code was added on top of it in
this release.

## Scope of v1

Single-host emulated links with CPU training on synthetic data. Planned for the next
releases: multi-machine measurements, XDP measurement data, larger models and node
counts, GPU workloads and multi-node Kubernetes runs.
