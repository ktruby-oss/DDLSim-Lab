# Architecture

DDLSim-Lab 1.0 has two layers.

- `main.py`: entry point. Runs each experiment (fault injection, monitoring, benchmarking,
  reporting) and gives access to every other `ddlsim` command.
- `examples/original_demo.py`: the original 2025 prototype (single host, delay modeled in software),
  kept for the record and superseded by the platform.
- `ddlsim/`: the experiment platform, with real packet-level faults.

| Package | Role |
| --- | --- |
| `ddlsim.netem` | Validated conditions, guarded tc/netem controller, scenarios, recovery |
| `ddlsim.cluster` | Namespace nodes, Docker and SSH node adapters, job coordinator |
| `ddlsim.monitor` | Interface counters, ping probe, CSV sampler, XDP counter |
| `ddlsim.bench` | DDP workload, TCP goodput probe, experiment runner |
| `ddlsim.analysis` | Statistics, charts, CSV/JSON/Markdown/HTML reports |
| `ddlsim.web` | Local dashboard |
| `deploy/` | Helm chart, Prometheus and Grafana stack, bare-metal scripts |

## Topology

```
          sandbox network namespace (bridge ddlbr0)
          |                  |
      veth pair          veth pair
          |                  |
   node0 10.77.0.1     node1 10.77.0.2     ... each with netem on eth0 egress
```

Faults apply to egress, so a 50 ms delay on both nodes adds about 100 ms round trip.
The measurement path is real Linux kernel networking. All nodes share one CPU and
memory, so results describe network effects, not multi-machine hardware performance.

## Run layout

```
results/<run>/config.json environment.json status.json
results/<run>/raw/<scenario>/rep<N>/ ping.json throughput.json ddp.json
                                     samples.csv qdisc.json events.json nodes.json
results/<run>/summary.csv summary.json report.md report.html charts/
```
