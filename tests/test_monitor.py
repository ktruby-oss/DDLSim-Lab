"""Monitoring tests: parsers, XDP compile and attach, live sampling fallback."""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ddlsim.monitor.counters import parse_net_dev
from ddlsim.monitor.probe import parse_ping
from ddlsim.monitor.xdp import compile_command, parse_map_dump

try:
    from sandbox import AVAILABLE, REASON, run_sandboxed
except ImportError:
    from tests.sandbox import AVAILABLE, REASON, run_sandboxed

CLANG = shutil.which("clang")
ZIG = importlib.util.find_spec("ziglang") is not None
CAN_XDP = os.geteuid() == 0 and CLANG and shutil.which("bpftool") and AVAILABLE


class ParserTests(unittest.TestCase):
    def test_net_dev(self):
        text = "h\nh\n  eth0: 100 2 0 1 0 0 0 0 300 4 0 5 0 0 0 0\n"
        self.assertEqual(parse_net_dev(text)["eth0"]["tx_bytes"], 300)
        self.assertEqual(parse_net_dev(text)["eth0"]["rx_dropped"], 1)

    def test_ping(self):
        text = ("64 bytes from 10.0.0.2: icmp_seq=1 ttl=64 time=10.0 ms\n"
                "64 bytes from 10.0.0.2: icmp_seq=2 ttl=64 time=14.0 ms\n"
                "64 bytes from 10.0.0.2: icmp_seq=2 ttl=64 time=14.1 ms (DUP!)\n"
                "4 packets transmitted, 2 received, +1 duplicates, 50% packet loss, time 1ms\n")
        result = parse_ping(text)
        self.assertEqual((result["loss_pct"], result["jitter_ms"], result["duplicates"]), (50, 4, 1))

    def test_map_dump_formats(self):
        formatted = [{"formatted": {"key": 0, "values": [
            {"cpu": 0, "value": {"packets": 2, "bytes": 100}},
            {"cpu": 1, "value": {"packets": 1, "bytes": 50}}]}}]
        le = lambda n, size: [f"0x{b:02x}" for b in n.to_bytes(size, "little")]
        raw = [{"key": le(1, 4), "values": [{"cpu": 0, "value": le(7, 8) + le(900, 8)}]}]
        self.assertEqual(parse_map_dump(formatted)["total"], {"packets": 3, "bytes": 150})
        self.assertEqual(parse_map_dump(raw)["tcp"], {"packets": 7, "bytes": 900})


class XdpTests(unittest.TestCase):
    @unittest.skipUnless(CLANG or ZIG, "needs clang (or the ziglang package)")
    def test_program_compiles_to_bpf(self):
        with tempfile.TemporaryDirectory() as build:
            obj = Path(build) / "xdp.o"
            if CLANG:
                command = compile_command(obj)
            else:
                command = [sys.executable, "-m", "ziglang", "cc", "-target", "bpfel-freestanding",
                           "-O2", "-g", "-isystem", "/usr/include", *compile_command(obj)[5:]]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(obj.read_bytes()[18:20], b"\xf7\x00")  # ELF machine = BPF

    @unittest.skipUnless(CAN_XDP, "needs root, clang and bpftool to load XDP")
    def test_attach_counts_icmp(self):
        result = run_sandboxed("""
from ddlsim.cluster.netns import NetnsCluster
from ddlsim.monitor.xdp import XdpCounter
with NetnsCluster(2) as cluster:
    a, b = cluster.nodes
    with XdpCounter("eth0", netns_pid=b.pid) as counter:
        a.run(["ping", "-c", "5", "-i", "0.05", b.address])
        stats = counter.read()
    assert stats["icmp"]["packets"] >= 5, stats
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(AVAILABLE, REASON)
class FallbackTests(unittest.TestCase):
    def test_counters_sampling_sees_real_traffic(self):
        result = run_sandboxed("""
import csv, tempfile, os, time
from ddlsim.cluster.netns import NetnsCluster
from ddlsim.monitor.sampler import Sampler
with NetnsCluster(2) as cluster:
    a, b = cluster.nodes
    path = os.path.join(tempfile.mkdtemp(), "s.csv")
    with Sampler({"node0": (f"/proc/{a.pid}/net/dev", "eth0", None)}, path, 0.1):
        a.run(["ping", "-c", "20", "-i", "0.05", "-s", "1000", b.address])
    rows = list(csv.DictReader(open(path)))
    assert int(rows[-1]["tx_bytes"]) > 20000, rows[-1]
    assert max(float(r["tx_mbit_s"] or 0) for r in rows) > 0
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
