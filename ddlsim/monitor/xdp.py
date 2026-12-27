"""Load the XDP counter with iproute2 and read its map with bpftool."""

import json
import platform
import shutil
import tempfile
from pathlib import Path

from ..netem.controller import run_command

SOURCE = Path(__file__).parent / "ebpf" / "xdp_counter.bpf.c"
SLOTS = ("total", "tcp", "udp", "icmp", "other")


class XdpUnavailable(RuntimeError):
    """XDP cannot be used here; the message says why."""


def compile_command(output, compiler="clang"):
    return [compiler, "-O2", "-g", "-target", "bpf",
            f"-I/usr/include/{platform.machine()}-linux-gnu", "-c", str(SOURCE), "-o", str(output)]


def parse_map_dump(entries):
    """Sum per-CPU values from `bpftool -j map dump` (BTF formatted or raw hex)."""
    def number(raw):
        if isinstance(raw, list):
            return int.from_bytes(bytes(int(byte, 16) for byte in raw), "little")
        return int(raw)

    totals = {}
    for entry in entries:
        data = entry.get("formatted", entry)
        slot = number(data["key"])
        packets = size = 0
        for cpu in data["values"]:
            value = cpu["value"]
            if isinstance(value, dict):
                packets, size = packets + value["packets"], size + value["bytes"]
            else:
                packets, size = packets + number(value[:8]), size + number(value[8:16])
        totals[SLOTS[slot]] = {"packets": packets, "bytes": size}
    return totals


class XdpCounter:
    """``with XdpCounter("eth1") as counter: counter.read()``. Detaches on exit."""

    def __init__(self, interface, netns_pid=None, runner=run_command):
        self.interface, self.runner = interface, runner
        self.prefix = ["nsenter", "-t", str(netns_pid), "-n"] if netns_pid else []
        self.map_id = None

    def _link(self):
        out = self.runner(self.prefix + ["ip", "-d", "-j", "link", "show", "dev", self.interface])
        return json.loads(out)[0]

    def __enter__(self):
        missing = [tool for tool in ("clang", "bpftool", "ip") if not shutil.which(tool)]
        if missing:
            raise XdpUnavailable(f"missing tool(s): {', '.join(missing)}")
        try:
            if self._link().get("xdp"):
                raise XdpUnavailable(f"{self.interface} already has an XDP program")
            with tempfile.TemporaryDirectory() as build:
                obj = Path(build) / "xdp.o"
                self.runner(compile_command(obj))
                self.runner(self.prefix + ["ip", "link", "set", "dev", self.interface,
                                           "xdpgeneric", "obj", str(obj), "sec", "xdp"])
            try:
                program = self._link()["xdp"]
                program = program.get("prog") or program["attached"][0]["prog"]
                info = json.loads(self.runner(["bpftool", "-j", "prog", "show", "id",
                                               str(program["id"])]))
                self.map_id = info["map_ids"][0]
            except BaseException:
                self.__exit__()
                raise
        except XdpUnavailable:
            raise
        except (RuntimeError, OSError, KeyError, IndexError, ValueError) as exc:
            raise XdpUnavailable(str(exc)) from exc
        return self

    def read(self):
        return parse_map_dump(json.loads(self.runner(
            ["bpftool", "-j", "map", "dump", "id", str(self.map_id)])))

    def __exit__(self, *exc):
        self.runner(self.prefix + ["ip", "link", "set", "dev", self.interface, "xdpgeneric", "off"])
