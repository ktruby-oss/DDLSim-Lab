# DDLSim-Lab results: v1-benchmark

## Environment and method

- 2 nodes, 3 repetitions per scenario, seed 42.
- date_utc: 2026-12-27T22:33:24+00:00
- kernel: 7.3.4
- machine: x86_64
- python: 3.10.12
- cpu_count: 1
- topology: single host; Linux network namespaces joined by veth and a bridge; netem on each node's egress
- torch: 2.7.1+cpu
- base_commit: f4c6c322f58a2c385bdc8e9d9181e3a917a2d9a5

## Scenarios (applied to each node's egress)

| Scenario | Conditions |
| --- | --- |
| baseline | No injected faults |
| high_latency | 50 ms one-way delay per node |
| packet_loss | 2% random loss |
| limited_bandwidth | 20 Mbit/s egress limit |
| combined | 30 ms delay, 5 ms jitter, 1% loss, 50 Mbit/s |
| outage_recovery | Link down for 2 s, then back |

## Round-trip latency (ms)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 600 | 0.0544 | 0.059 | 0.071 | 0.077 | - |
| high_latency | 600 | 100 | 100 | 100 | 100 | +169,392% |
| packet_loss | 567 | 0.0568 | 0.051 | 0.0847 | 0.11 | -14% |
| limited_bandwidth | 600 | 0.149 | 0.141 | 0.18 | 0.242 | +139% |
| combined | 589 | 60.2 | 60 | 71.9 | 77.1 | +101,595% |
| outage_recovery | 180 | 0.0561 | 0.052 | 0.1 | 0.107 | -12% |

## Jitter (mean consecutive RTT difference) (ms)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 3 | 0.00749 | 0.00744 | 0.00772 | 0.00774 | - |
| high_latency | 3 | 0.0134 | 0 | 0.0362 | 0.0394 | -100% |
| packet_loss | 3 | 0.0112 | 0.0107 | 0.0144 | 0.0148 | +44% |
| limited_bandwidth | 3 | 0.0253 | 0.0232 | 0.0345 | 0.0355 | +212% |
| combined | 3 | 7.87 | 7.88 | 8.15 | 8.17 | +105,843% |
| outage_recovery | 3 | 0.011 | 0.008 | 0.0165 | 0.0172 | +8% |

## Ping loss (round trip) (%)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 3 | 0 | 0 | 0 | 0 | - |
| high_latency | 3 | 0 | 0 | 0 | 0 | - |
| packet_loss | 3 | 5.5 | 5.5 | 6.4 | 6.48 | - |
| limited_bandwidth | 3 | 0 | 0 | 0 | 0 | - |
| combined | 3 | 1.83 | 2 | 2.45 | 2.49 | - |
| outage_recovery | 3 | 25 | 25 | 25 | 25 | - |

## TCP goodput (Mbit/s)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 3 | 6,849 | 6,873 | 6,892 | 6,894 | - |
| high_latency | 3 | 16.6 | 16.8 | 16.8 | 16.8 | -100% |
| packet_loss | 3 | 87.9 | 97 | 97 | 97 | -99% |
| limited_bandwidth | 3 | 19.1 | 19.1 | 19.1 | 19.1 | -100% |
| combined | 3 | 2.19 | 1.99 | 2.59 | 2.64 | -100% |

## DDP training step time (ms)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 90 | 2.49 | 2.33 | 4.24 | 5.67 | - |
| high_latency | 90 | 204 | 203 | 205 | 206 | +8,641% |
| packet_loss | 90 | 20.8 | 3.07 | 131 | 217 | +32% |
| limited_bandwidth | 90 | 149 | 148 | 153 | 159 | +6,266% |
| combined | 90 | 1,580 | 1,535 | 2,174 | 2,433 | +65,844% |

## DDP measured steps total (s)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 3 | 0.0748 | 0.0698 | 0.0837 | 0.085 | - |
| high_latency | 3 | 6.11 | 6.11 | 6.11 | 6.11 | +8,657% |
| packet_loss | 3 | 0.624 | 0.639 | 1.01 | 1.04 | +816% |
| limited_bandwidth | 3 | 4.47 | 4.46 | 4.5 | 4.5 | +6,290% |
| combined | 3 | 47.4 | 46.4 | 49.6 | 49.9 | +66,396% |

## DDP CPU time per rank (s)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 6 | 1.45 | 1.46 | 1.47 | 1.47 | - |
| high_latency | 6 | 1.45 | 1.5 | 1.52 | 1.53 | +3% |
| packet_loss | 6 | 1.45 | 1.44 | 1.52 | 1.52 | -1% |
| limited_bandwidth | 6 | 1.5 | 1.56 | 1.57 | 1.57 | +7% |
| combined | 6 | 1.54 | 1.59 | 1.6 | 1.61 | +9% |

## DDP peak memory per rank (MB)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 6 | 282 | 282 | 283 | 283 | - |
| high_latency | 6 | 282 | 282 | 282 | 282 | -0% |
| packet_loss | 6 | 282 | 282 | 282 | 282 | -0% |
| limited_bandwidth | 6 | 282 | 282 | 282 | 282 | -0% |
| combined | 6 | 282 | 282 | 282 | 282 | -0% |

## Link utilisation (goodput / configured rate) (%)

| Scenario | n | Mean | Median | P95 | P99 | Median vs baseline |
| --- | --- | --- | --- | --- | --- | --- |
| limited_bandwidth | 3 | 95.6 | 95.6 | 95.6 | 95.6 | - |
| combined | 3 | 4.39 | 3.98 | 5.18 | 5.29 | - |

## Charts

![rtt_ms](charts/rtt_ms.png)

![jitter_ms](charts/jitter_ms.png)

![ping_loss_pct](charts/ping_loss_pct.png)

![throughput_mbit_s](charts/throughput_mbit_s.png)

![step_ms](charts/step_ms.png)

![latency_over_time](charts/latency_over_time.png)

![throughput_over_time](charts/throughput_over_time.png)

