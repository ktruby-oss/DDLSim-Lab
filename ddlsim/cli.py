"""Command line: python -m ddlsim <command>."""

import argparse
import json
import signal
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .netem import (BUILTIN_SCENARIOS, NetemController, NetworkConditions, SafetyError, recover)


def _interrupt(*_):
    # Raise once so context managers restore the network; ignore repeats during cleanup.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise KeyboardInterrupt


def _run(args, argv):
    from .bench.runner import ExperimentConfig, run_experiment
    from .cluster.netns import enter_sandbox
    data = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}
    for key in ("name", "nodes", "repetitions", "steps", "backend"):
        if getattr(args, key) is not None:
            data[key] = getattr(args, key)
    if args.scenario:
        data["scenarios"] = args.scenario
    config = ExperimentConfig.from_dict(data)
    enter_sandbox(argv)
    out = args.out or (Path("results") /
                       datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%SZ"))
    status = run_experiment(config, out)
    from .analysis.report import generate
    if status["done"]:
        generate(out)
    print(f"{status['state']}: {out}")
    for error in status["errors"]:
        print(error, file=sys.stderr)
    return 0 if status["state"] == "completed" else 1


def _apply(args):
    conditions = NetworkConditions(
        latency_ms=args.latency, jitter_ms=args.jitter, loss_pct=args.loss,
        corrupt_pct=args.corrupt, duplicate_pct=args.duplicate, reorder_pct=args.reorder,
        rate_mbit=args.rate, down=args.down)
    if not 0 < args.duration <= 3600:
        raise ValueError("--duration must be between 0 and 3600 seconds")
    with NetemController(args.interface, args.allow, dry_run=args.dry_run,
                         allow_default_route=args.allow_default_route) as controller:
        controller.apply(conditions)
        for command in controller.commands:
            print(" ".join(command))
        if not args.dry_run:
            print(f"applied for {args.duration:g}s, Ctrl+C restores now", flush=True)
            time.sleep(args.duration)
    print("dry run, nothing changed" if args.dry_run else "restored")
    return 0


def _monitor(args):
    from .monitor.sampler import Sampler
    from .monitor.xdp import XdpCounter, XdpUnavailable
    sources = {args.interface: ("/proc/net/dev", args.interface, None)}
    counter = None
    if args.xdp:
        counter = XdpCounter(args.interface)
        try:
            counter.__enter__()
        except XdpUnavailable as exc:
            print(f"XDP unavailable, using interface counters only: {exc}", file=sys.stderr)
            counter = None
    try:
        with Sampler(sources, args.out, args.interval):
            time.sleep(args.duration)
    finally:
        if counter:
            try:
                stats = counter.read()
                Path(f"{args.out}.xdp.json").write_text(json.dumps(stats, indent=2) + "\n")
            finally:
                counter.__exit__()
    print(f"samples written to {args.out}")
    return 0


def parser():
    root = argparse.ArgumentParser(prog="ddlsim", description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run an experiment on a namespace cluster")
    run.add_argument("--config", help="experiment JSON")
    run.add_argument("--out", help="new run directory")
    run.add_argument("--name")
    run.add_argument("--scenario", action="append", help="built-in name or JSON file; repeatable")
    run.add_argument("--nodes", type=int)
    run.add_argument("--repetitions", type=int)
    run.add_argument("--steps", type=int)
    run.add_argument("--backend", choices=("gloo", "zmq"))

    commands.add_parser("scenarios", help="list built-in scenarios")
    report = commands.add_parser("report", help="rebuild reports from raw data")
    report.add_argument("run_dir")
    compare = commands.add_parser("compare", help="compare two runs")
    compare.add_argument("run_a")
    compare.add_argument("run_b")
    commands.add_parser("recover", help="restore interfaces left by a crashed experiment")

    apply = commands.add_parser("apply", help="shape a real interface for a limited time (root)")
    apply.add_argument("--interface", required=True)
    apply.add_argument("--allow", action="append", required=True,
                       help="interfaces that may be touched; repeatable")
    apply.add_argument("--duration", type=float, required=True, help="seconds, then restore")
    for name in ("latency", "jitter", "loss", "corrupt", "duplicate", "reorder", "rate"):
        apply.add_argument(f"--{name}", type=float, default=0)
    apply.add_argument("--down", action="store_true")
    apply.add_argument("--dry-run", action="store_true")
    apply.add_argument("--allow-default-route", action="store_true")

    monitor = commands.add_parser("monitor", help="sample one interface to CSV")
    monitor.add_argument("--interface", required=True)
    monitor.add_argument("--duration", type=float, default=10)
    monitor.add_argument("--interval", type=float, default=1)
    monitor.add_argument("--out", default="samples.csv")
    monitor.add_argument("--xdp", action="store_true", help="also count with XDP (root)")

    export = commands.add_parser("export", help="Prometheus metrics endpoint")
    export.add_argument("--host", default="127.0.0.1")
    export.add_argument("--port", type=int, default=9100)
    export.add_argument("--results", default="results")

    web = commands.add_parser("web", help="local dashboard")
    web.add_argument("--port", type=int, default=8080)
    web.add_argument("--results", default="results")
    return root


def main(argv=None, run=None):
    """Run one command. ``run`` replaces the handler of the ``run`` command."""
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser().parse_args(argv)
    signal.signal(signal.SIGTERM, _interrupt)
    signal.signal(signal.SIGINT, _interrupt)
    try:
        if args.command == "run":
            return (run or _run)(args, argv)
        if args.command == "apply":
            return _apply(args)
        if args.command == "monitor":
            return _monitor(args)
        if args.command == "scenarios":
            for scenario in BUILTIN_SCENARIOS.values():
                print(f"{scenario.name:20} {scenario.description}")
        elif args.command == "report":
            from .analysis.report import generate
            print(*generate(args.run_dir), sep="\n")
        elif args.command == "compare":
            from .analysis.report import compare
            print(json.dumps(compare(args.run_a, args.run_b), indent=2))
        elif args.command == "recover":
            print(recover() or "nothing to recover")
        elif args.command == "export":
            from .monitor.exporter import make_server
            with make_server(args.host, args.port, args.results) as server:
                print(f"metrics on http://{args.host}:{server.server_port}/metrics", flush=True)
                server.serve_forever()
        elif args.command == "web":
            from .web.server import serve
            serve(args.port, args.results)
        return 0
    except KeyboardInterrupt:
        print("interrupted; network settings restored", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, SafetyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
