# Using the platform

## Requirements

- Linux with the `sch_netem` kernel module
- `iproute2`, `iputils-ping`, `util-linux` (`unshare`, `nsenter`)
- Root, or unprivileged user namespaces (on Ubuntu 24.04 use `sudo`)
- Python 3.10+, PyTorch with Gloo for the training workload, Matplotlib for charts

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1
pip install matplotlib
```

## Run

```bash
python -m ddlsim scenarios
python -m ddlsim run --config configs/v1_benchmark.json --out results/my-run
python -m ddlsim run --scenario baseline --scenario packet_loss --repetitions 1
python -m ddlsim report results/my-run           # rebuild reports from raw data
python -m ddlsim compare results/v1 results/my-run
python -m ddlsim web                             # http://127.0.0.1:8080
```

`run` creates an isolated network namespace first, so it never changes host interfaces.

The dashboard creates, starts and stops experiments, shows live transmit rate and
drops, plots results, compares runs and downloads reports. It listens on
127.0.0.1 only. For a remote server use an SSH tunnel.

## Shaping a real interface

This changes the live network. It needs root, an explicit allow-list and a duration,
after which the interface is restored.

```bash
sudo python -m ddlsim apply --interface eth1 --allow eth1 --latency 40 --loss 1 --duration 60
python -m ddlsim apply --interface eth1 --allow eth1 --loss 1 --duration 60 --dry-run
sudo python -m ddlsim recover      # after a crash or SIGKILL
```

The default-route interface is refused unless `--allow-default-route` is given.
Interfaces that already have a configured root qdisc are refused.

## Scenarios

A scenario is JSON, either static (`conditions`) or a timeline (`steps`):

```json
{"name": "flap", "steps": [
  {"duration_s": 3, "conditions": {}},
  {"duration_s": 2, "conditions": {"down": true}},
  {"duration_s": 3, "conditions": {}}
]}
```

Condition keys: `latency_ms`, `jitter_ms`, `loss_pct`, `corrupt_pct`,
`duplicate_pct`, `reorder_pct`, `rate_mbit`, `down`, `limit`.
Timeline scenarios record reachability (ping) and counters over time.

## Monitoring

```bash
python -m ddlsim monitor --interface eth0 --duration 30 --out samples.csv
sudo python -m ddlsim monitor --interface eth0 --duration 30 --xdp
```

Counters need no privileges. `--xdp` also loads `xdp_counter.bpf.c` (needs root,
`clang`, `linux-libc-dev`, `bpftool`) and writes `samples.csv.xdp.json`. If XDP is
not possible, the reason is printed and counter sampling continues. XDP sees
ingress only. Latency comes from the ping probe.

## Docker (two containers)

```bash
DELAY_MS=20 docker compose up --build --abort-on-container-failure
```

## Several machines

Install the same checkout on each machine, then start one rank per machine:

```bash
RANK=0 WORLD_SIZE=2 MASTER_ADDR=<ip-of-machine-0> MASTER_PORT=29500 \
  GLOO_SOCKET_IFNAME=eth0 python -m ddlsim.bench.ddp_workload
# on the second machine: the same command with RANK=1
```

`ddlsim.cluster.SshNode` with `Coordinator` can launch and collect these ranks from
one machine. Open the rendezvous and Gloo ports only between the test machines.
See [deployment.md](deployment.md) for Kubernetes, Grafana and bare metal. Multi-machine
measurements are planned for the next release.

## Transports: Gloo, ZeroMQ, MPI

| Backend | How gradients move | Start |
| --- | --- | --- |
| `gloo` (default) | PyTorch DDP all-reduce | `python -m ddlsim run` |
| `zmq` | Star: rank 0 gathers, averages, returns (pyzmq) | `python -m ddlsim run --backend zmq` |
| `mpi` | `MPI_Allreduce` (mpi4py) | `mpiexec -n 2 python -m ddlsim.bench.ddp_workload --backend mpi` |

The transports use different algorithms, so their step times are not a like-for-like
library comparison. Published v1 results use Gloo. MPI is tested with local ranks;
MPI across machines (`mpiexec --hostfile hosts`) and inside the namespace runner is
planned for the next release.
