"""Start one DDP rank on each machine over SSH and collect the results.

    python deploy/bare-metal/launch.py deploy/bare-metal/hosts.example.json --dry-run

It does not change any network setting. To add faults, use `ddlsim apply` on a
dedicated test interface of each machine (never the SSH interface).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ddlsim.cluster.nodes import Coordinator, SshNode  # noqa: E402


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if len(data["hosts"]) < 2:
        raise ValueError("list at least two hosts")
    nodes = [SshNode(h["name"], h["address"], h.get("ssh"), h.get("workdir", "DDLSim-Lab"))
             for h in data["hosts"]]
    interfaces = {h["name"]: h["interface"] for h in data["hosts"]}

    def job(rank, node):
        env = {"RANK": rank, "WORLD_SIZE": len(nodes), "MASTER_ADDR": nodes[0].address,
               "MASTER_PORT": data.get("port", 29500),
               "GLOO_SOCKET_IFNAME": interfaces[node.name]}
        return [data.get("python", ".venv/bin/python"), "-m", "ddlsim.bench.ddp_workload",
                "--steps", str(data.get("steps", 30))], env

    return nodes, job


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("hosts")
    parser.add_argument("--out", default="results/bare-metal.json")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    nodes, job = load(args.hosts)
    if args.dry_run:
        for rank, node in enumerate(nodes):
            print(" ".join(node.wrap(*job(rank, node))))
        return 0
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    coordinator = Coordinator(nodes, args.out)
    coordinator.run(job, args.timeout)
    print(f"{'completed' if coordinator.succeeded else 'failed'}: {args.out}")
    return 0 if coordinator.succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
