<!-- PROPOSAL for the maintainer's approval. README.md has not been changed. -->
# DDLSim-Lab

Network fault injection and distributed training experiments on Linux.

DDLSim-Lab applies real kernel faults with tc/netem (latency, jitter, loss,
corruption, duplication, reordering, bandwidth limits, outages), runs PyTorch DDP
across isolated network nodes, records raw measurements and builds reproducible
reports. It includes a command line, a local web dashboard, interface-counter
monitoring and an XDP packet counter.

## Quick start

```bash
git clone https://github.com/ktruby-oss/DDLSim-Lab.git && cd DDLSim-Lab
pip install -r requirements.txt
python -m ddlsim run --config configs/v1_benchmark.json --out results/my-run
python -m ddlsim web
```

## Documentation

- [Using the platform](../platform.md)
- [Architecture](../architecture.md)
- [v1 results](../results-v1.md)
- [Related projects](../comparison.md)
- [Roadmap](../../ROADMAP.md)

## Why we are looking for hardware

v1 measurements come from two emulated nodes on a single CPU. Dedicated machines are
needed to measure real links between hosts, more nodes, larger models and XDP on
physical network cards.

## License

MIT
