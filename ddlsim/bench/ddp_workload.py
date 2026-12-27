"""One training rank (Gloo DDP, ZeroMQ or MPI). Prints a JSON result as its last line.

Rank and rendezvous come from RANK, WORLD_SIZE, MASTER_ADDR, MASTER_PORT, so the
same command works in namespaces, containers and on separate machines. With
``--backend mpi`` the rank comes from mpiexec instead.
"""

import argparse
import json
import os
import resource
import time
from datetime import timedelta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--hidden", type=int, default=256)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--backend", choices=("gloo", "zmq", "mpi"), default="gloo")
    args = parser.parse_args()

    import torch
    import torch.distributed as dist
    from torch import nn
    from torch.nn.parallel import DistributedDataParallel as DDP

    torch.set_num_threads(1)
    transport = None
    if args.backend == "gloo":
        dist.init_process_group("gloo", timeout=timedelta(seconds=180))
        rank, world_size = dist.get_rank(), dist.get_world_size()
    else:
        from .transports import MpiTransport, ZmqTransport
        transport = ZmqTransport() if args.backend == "zmq" else MpiTransport()
        rank, world_size = transport.rank, transport.world_size
    try:
        torch.manual_seed(args.seed)  # same initial weights on every rank
        model = nn.Sequential(nn.Linear(64, args.hidden), nn.ReLU(),
                              nn.Linear(args.hidden, args.hidden), nn.ReLU(),
                              nn.Linear(args.hidden, 10))
        if transport is None:
            model = DDP(model)
        optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
        data = torch.Generator().manual_seed(args.seed + rank)
        steps, losses = [], []
        for step in range(args.warmup + args.steps):
            inputs = torch.randn(args.batch, 64, generator=data)
            targets = torch.randn(args.batch, 10, generator=data)
            if transport is None:
                dist.barrier()
            else:
                transport.average(torch.zeros(1))
            start = time.perf_counter()
            optimizer.zero_grad()
            loss = nn.functional.mse_loss(model(inputs), targets)
            loss.backward()  # with Gloo, gradients are all-reduced here
            if transport is not None:
                gradients = [p.grad for p in model.parameters()]
                flat = torch.cat([g.reshape(-1) for g in gradients])
                transport.average(flat)
                for gradient, part in zip(gradients, flat.split([g.numel() for g in gradients])):
                    gradient.copy_(part.view_as(gradient))
            optimizer.step()
            if step >= args.warmup:
                steps.append(round(1000 * (time.perf_counter() - start), 3))
                losses.append(round(loss.item(), 5))
        usage = resource.getrusage(resource.RUSAGE_SELF)
        print(json.dumps({
            "rank": rank, "world_size": world_size, "backend": args.backend,
            "host_pid": os.getpid(), "step_ms": steps, "losses": losses,
            "model_bytes": sum(p.numel() * p.element_size() for p in model.parameters()),
            "cpu_s": round(usage.ru_utime + usage.ru_stime, 3),
            "max_rss_mb": round(usage.ru_maxrss / 1024, 1)}), flush=True)
    finally:
        if transport is None:
            dist.destroy_process_group()
        else:
            transport.close()


if __name__ == "__main__":
    main()
