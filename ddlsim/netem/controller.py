"""Guarded tc/netem controller.

Safety rules:
* an interface is touched only if the caller lists it in ``allowed``;
* loopback and default-route interfaces are refused unless explicitly enabled;
* interfaces with a user-configured root qdisc are refused, because deleting our
  netem qdisc could not restore that configuration;
* a journal entry is written before every change, so ``recover()`` can restore
  interfaces after a crash or SIGKILL.
"""

import json
import os
import re
import subprocess
from pathlib import Path

from .conditions import NetworkConditions

_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,15}$")
_DEFAULT_QDISCS = {"noqueue", "pfifo_fast", "fq_codel", "mq", "pfifo", "fq"}


class SafetyError(RuntimeError):
    """A requested network change was refused."""


def default_state_dir():
    return Path(os.environ.get("DDLSIM_STATE_DIR", f"/tmp/ddlsim-state-{os.getuid()}"))


def run_command(argv):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=20, check=False)
    if result.returncode:
        raise RuntimeError(f"{' '.join(argv)} failed: {result.stderr.strip()}")
    return result.stdout


class NetemController:
    """Apply and remove netem on one interface, optionally in another netns (by PID)."""

    def __init__(self, interface, allowed, *, netns_pid=None, allow_default_route=False,
                 allow_loopback=False, dry_run=False, state_dir=None, runner=run_command):
        if not isinstance(interface, str) or not _NAME.match(interface) or interface.startswith("-"):
            raise SafetyError(f"invalid interface name: {interface!r}")
        if interface not in set(allowed or ()):
            raise SafetyError(f"{interface} is not in the allowed interface list")
        if interface == "lo" and not allow_loopback:
            raise SafetyError("refusing to shape loopback without allow_loopback")
        self.interface = interface
        self.netns_pid = netns_pid
        self.allow_default_route = allow_default_route
        self.dry_run = dry_run
        self.runner = runner
        self.commands = []  # Every mutating command, for logs and dry runs.
        self.active = False
        suffix = f"-{netns_pid}" if netns_pid else ""
        self.journal = Path(state_dir or default_state_dir()) / f"{interface}{suffix}.json"

    def _prefix(self):
        return ["nsenter", "-t", str(self.netns_pid), "-n"] if self.netns_pid else []

    def _read(self, *argv):
        return self.runner(self._prefix() + list(argv))

    def _mutate(self, *argv):
        command = self._prefix() + list(argv)
        self.commands.append(command)
        if not self.dry_run:
            self.runner(command)

    def root_qdisc(self):
        entries = json.loads(self._read("tc", "-j", "qdisc", "show", "dev", self.interface) or "[]")
        for entry in entries:
            if entry.get("root"):
                return entry
        return entries[0] if entries else {}

    def _check(self):
        """Read-only checks run before the first change."""
        routes = json.loads(self._read("ip", "-j", "route", "show", "default") or "[]")
        if not self.allow_default_route and any(r.get("dev") == self.interface for r in routes):
            raise SafetyError(
                f"{self.interface} carries the default route; shaping it can cut remote access")
        qdisc = self.root_qdisc()
        if qdisc and (qdisc.get("kind") not in _DEFAULT_QDISCS or qdisc.get("handle") != "0:"):
            raise SafetyError(
                f"{self.interface} already has a configured root qdisc ({qdisc.get('kind')})")
        return qdisc

    def apply(self, conditions: NetworkConditions):
        """Apply or replace conditions. Clean conditions restore the interface."""
        if conditions.is_clean:
            self.restore()
            return
        if not self.active:
            if not self.dry_run:
                original = self._check()
                self.journal.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                try:
                    with open(self.journal, "x", encoding="utf-8") as handle:
                        json.dump({"interface": self.interface, "netns_pid": self.netns_pid,
                                   "original": original, "owner_pid": os.getpid()}, handle)
                except FileExistsError:
                    raise SafetyError(
                        f"{self.interface} is in use by another experiment, or a previous one "
                        "crashed (run `python -m ddlsim recover`)") from None
            verb = "add"
        else:
            verb = "change"
        try:
            # `replace` keeps old netem options that are not named, so rebuild instead.
            if verb == "change":
                self._mutate("tc", "qdisc", "del", "dev", self.interface, "root")
            self._mutate("tc", "qdisc", "add", "dev", self.interface, "root", "handle", "1:",
                         "netem", *conditions.netem_args())
        except Exception:
            self.active = True
            self.restore()
            raise
        self.active = True

    def statistics(self):
        """Kernel counters of the netem qdisc (bytes, packets, drops)."""
        entries = json.loads(self._read("tc", "-s", "-j", "qdisc", "show", "dev",
                                        self.interface) or "[]")
        return next((e for e in entries if e.get("kind") == "netem"), {})

    def restore(self):
        """Remove our netem qdisc. Safe to call more than once."""
        if not self.active:
            return
        if self.dry_run or self.root_qdisc().get("kind") == "netem":
            self._mutate("tc", "qdisc", "del", "dev", self.interface, "root")
        self.journal.unlink(missing_ok=True)
        self.active = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.restore()


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def recover(state_dir=None, runner=run_command):
    """Restore interfaces left shaped by a process that no longer exists."""
    report = []
    for path in Path(state_dir or default_state_dir()).glob("*.json"):
        entry = json.loads(path.read_text(encoding="utf-8"))
        if _alive(entry["owner_pid"]):
            report.append((entry["interface"], "still owned by a running process"))
            continue
        pid = entry["netns_pid"]
        if pid and not _alive(pid):
            path.unlink()
            report.append((entry["interface"], "namespace is gone"))
            continue
        controller = NetemController(entry["interface"], [entry["interface"]], netns_pid=pid,
                                     allow_loopback=True, state_dir=path.parent, runner=runner)
        controller.journal, controller.active = path, True
        controller.restore()
        report.append((entry["interface"], "restored"))
    return report
