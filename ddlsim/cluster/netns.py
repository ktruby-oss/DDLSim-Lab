"""Multi-node topology on one Linux machine using network namespaces.

Every node is its own network stack with an ``eth0`` veth, joined by a bridge.
The whole topology lives inside a throwaway namespace (see ``enter_sandbox``),
so host interfaces are never visible to it, and it disappears with the process.
"""

import os
import shutil
import subprocess
import sys
import time

from ..netem.controller import NetemController, run_command

_MARK = "DDLSIM_SANDBOX"


def in_sandbox():
    return os.environ.get(_MARK) == "1"


def sandbox_command(argv):
    """Prefix a command so it runs in a new, empty network namespace."""
    prefix = ["unshare", "-n"] if os.geteuid() == 0 else ["unshare", "-Urn"]
    return prefix + list(argv)


def sandbox_available():
    if not all(shutil.which(tool) for tool in ("unshare", "nsenter", "ip", "tc")):
        return False
    probe = sandbox_command(["sh", "-c", "ip link set lo up && ip link add v0 type veth peer name v1"
                             " && tc qdisc add dev v0 root netem delay 1ms"])
    return subprocess.run(probe, capture_output=True, check=False).returncode == 0


def enter_sandbox(module_args, program=("-m", "ddlsim")):
    """Re-exec ``python -m ddlsim ...`` (or ``program``) inside an isolated namespace (once)."""
    if in_sandbox():
        return
    if not sandbox_available():
        raise RuntimeError("network namespaces with netem are not available here; "
                           "run as root on Linux with the sch_netem module")
    os.environ[_MARK] = "1"
    command = sandbox_command([sys.executable, *program, *module_args])
    os.execvp(command[0], command)


class NetnsNode:
    def __init__(self, name, address, pid, holder):
        self.name, self.address, self.pid = name, address, pid
        self._holder = holder
        self.interface = "eth0"

    def wrap(self, argv, env=None):
        prefix = ["nsenter", "-t", str(self.pid), "-n"]
        if env:
            prefix += ["env", *[f"{k}={v}" for k, v in env.items()]]
        return prefix + list(argv)

    def popen(self, argv, env=None, **kwargs):
        return subprocess.Popen(self.wrap(argv, env), **kwargs)

    def run(self, argv, timeout=120):
        return subprocess.run(self.wrap(argv), capture_output=True, text=True,
                              timeout=timeout, check=False)

    def controller(self, **kwargs):
        return NetemController(self.interface, [self.interface], netns_pid=self.pid, **kwargs)

    def interface_counters(self):
        """Read counters of this namespace from /proc/<pid>/net/dev."""
        from ..monitor.counters import read_counters
        return read_counters(f"/proc/{self.pid}/net/dev").get(self.interface, {})


class NetnsCluster:
    """``with NetnsCluster(3) as cluster:`` gives nodes 10.77.0.1-3."""

    def __init__(self, size):
        if not in_sandbox():
            raise RuntimeError("NetnsCluster must run inside the sandbox (use the ddlsim CLI)")
        if not 2 <= size <= 64:
            raise ValueError("cluster size must be between 2 and 64")
        self.size = size
        self.nodes = []

    def __enter__(self):
        try:
            run_command(["ip", "link", "set", "lo", "up"])
            run_command(["ip", "link", "add", "ddlbr0", "type", "bridge"])
            run_command(["ip", "link", "set", "ddlbr0", "up"])
            for index in range(self.size):
                self._add_node(index)
        except BaseException:
            self.__exit__()
            raise
        return self

    def _add_node(self, index):
        holder = subprocess.Popen(["unshare", "-n", "sleep", "infinity"])
        own = os.readlink("/proc/self/ns/net")
        for _ in range(200):
            if holder.poll() is None and os.readlink(f"/proc/{holder.pid}/ns/net") != own:
                break
            time.sleep(0.01)
        else:
            holder.kill()
            raise RuntimeError("could not create a node namespace")
        node = NetnsNode(f"node{index}", f"10.77.0.{index + 1}", holder.pid, holder)
        self.nodes.append(node)
        host = f"ddlv{index}"
        run_command(["ip", "link", "add", host, "type", "veth", "peer", "name", "eth0",
                     "netns", str(holder.pid)])
        run_command(["ip", "link", "set", host, "master", "ddlbr0"])
        run_command(["ip", "link", "set", host, "up"])
        for argv in (["ip", "link", "set", "lo", "up"],
                     # Disable segmentation offload so netem drops/shapes real packets.
                     ["ip", "link", "set", "eth0", "gso_max_size", "1514", "gso_max_segs", "1"],
                     ["ip", "addr", "add", f"{node.address}/24", "dev", "eth0"],
                     ["ip", "link", "set", "eth0", "up"]):
            run_command(node.wrap(argv))

    def __exit__(self, *exc):
        for node in self.nodes:
            node._holder.kill()
            node._holder.wait()
        self.nodes = []
        subprocess.run(["ip", "link", "del", "ddlbr0"], capture_output=True, check=False)
