# Related projects

How DDLSim-Lab 1.0 relates to established tools. Descriptions come from each
project's own page (read 27 December 2026). No head-to-head benchmarks have been
run, so this compares scope, not performance.

| Project | Focus (in its own terms) | Where it is ahead of DDLSim-Lab 1.0 |
| --- | --- | --- |
| [Mininet](https://mininet.org/overview/) | Network emulator: virtual hosts, switches, controllers and links on one machine | Arbitrary topologies, OpenFlow/SDN, long-established Python API |
| [Pumba](https://github.com/alexei-led/pumba) | Chaos testing and network emulation for Docker, containerd and Podman | Works on any running container; kill, pause and stress faults |
| [Toxiproxy](https://github.com/Shopify/toxiproxy) | TCP proxy that simulates network conditions for testing and CI | Per-connection faults without root; mature client ecosystem |
| [Chaos Mesh](https://chaos-mesh.org/docs/simulate-network-chaos-on-kubernetes/) | Fault injection on Kubernetes (partition, netem, bandwidth) | Cluster-scale Kubernetes experiments |
| [ASTRA-sim](https://github.com/astra-sim/astra-sim) | Simulator of distributed AI systems: scheduling, collectives, hardware | Models large training systems and hardware that are not physically available |

## What DDLSim-Lab combines

- A real PyTorch DDP workload running over kernel-emulated links.
- Fault scenarios, raw measurements, P95/P99 statistics and reports in one command.
- A guarded netem controller with crash recovery.
- A published data set that can be rebuilt and re-run ([v1 results](results-v1.md)).

## Gaps to close next

Multi-node Kubernetes runs, custom topologies, partitions between selected node pairs,
multi-machine validation and larger workloads.
