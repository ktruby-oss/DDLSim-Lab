"""Safety and command construction tests with a mocked runner (no root needed)."""

import json
import tempfile
import unittest
from pathlib import Path

from ddlsim.netem import (BUILTIN_SCENARIOS, NetemController, NetworkConditions, SafetyError,
                          Scenario, ScenarioRunner, recover)


class FakeKernel:
    """Just enough of `ip` and `tc` to follow one root qdisc."""

    def __init__(self, default_dev="eth9", qdisc=None, fail_add=False):
        self.default_dev, self.fail_add, self.calls = default_dev, fail_add, []
        self.clean = {"kind": "noqueue", "handle": "0:", "root": True}
        self.qdisc = qdisc or self.clean

    def __call__(self, argv):
        self.calls.append(argv)
        if argv[:2] == ["ip", "-j"]:
            return json.dumps([{"dev": self.default_dev}])
        if "show" in argv:
            return json.dumps([self.qdisc])
        if "add" in argv:
            if self.fail_add:
                raise RuntimeError("Operation not permitted")
            self.qdisc = {"kind": "netem", "handle": "1:", "root": True}
        if "del" in argv:
            self.qdisc = self.clean
        return ""


class ConditionTests(unittest.TestCase):
    def test_invalid_values_are_rejected(self):
        for bad in ({"loss_pct": 101}, {"latency_ms": -1}, {"jitter_ms": 5},
                    {"reorder_pct": 5}, {"rate_mbit": float("nan")}, {"down": 1},
                    {"latency_ms": "10"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                NetworkConditions(**bad)
        with self.assertRaises(ValueError):
            NetworkConditions.from_dict({"latency": 3})

    def test_netem_arguments(self):
        args = NetworkConditions(latency_ms=30, jitter_ms=5, loss_pct=1, rate_mbit=50).netem_args()
        self.assertEqual(args, ["limit", "10000", "delay", "30ms", "5ms", "distribution", "normal",
                                "loss", "1%", "rate", "50mbit"])
        self.assertEqual(NetworkConditions(down=True).netem_args()[-2:], ["loss", "100%"])

    def test_builtin_scenarios_round_trip(self):
        for scenario in BUILTIN_SCENARIOS.values():
            self.assertEqual(Scenario.from_dict(scenario.to_dict()).steps, scenario.steps)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def make(self, kernel, interface="eth1", **kwargs):
        return NetemController(interface, ["eth1", "eth9", "lo"], runner=kernel,
                               state_dir=self.state, **kwargs)

    def test_refuses_unlisted_invalid_and_loopback_interfaces(self):
        for name in ("eth2", "eth1; reboot", "-h", "lo"):
            with self.subTest(name=name), self.assertRaises(SafetyError):
                self.make(FakeKernel(), name)

    def test_refuses_default_route_and_custom_qdisc_without_changes(self):
        for kernel, interface in ((FakeKernel(), "eth9"),
                                  (FakeKernel(qdisc={"kind": "htb", "handle": "1:", "root": True}),
                                   "eth1")):
            with self.assertRaises(SafetyError):
                self.make(kernel, interface).apply(NetworkConditions(loss_pct=1))
            self.assertFalse(any({"add", "del"} & set(call) for call in kernel.calls))

    def test_apply_restore_and_journal(self):
        kernel = FakeKernel()
        controller = self.make(kernel)
        with controller:
            controller.apply(NetworkConditions(latency_ms=10))
            self.assertTrue(controller.journal.exists())
            with self.assertRaises(SafetyError):  # second experiment on the same interface
                self.make(FakeKernel()).apply(NetworkConditions(loss_pct=1))
        self.assertEqual(kernel.qdisc, kernel.clean)
        self.assertFalse(controller.journal.exists())

    def test_failed_apply_leaves_nothing_behind(self):
        controller = self.make(FakeKernel(fail_add=True))
        with self.assertRaises(RuntimeError):
            controller.apply(NetworkConditions(loss_pct=1))
        self.assertFalse(controller.journal.exists())

    def test_dry_run_runs_nothing(self):
        kernel = FakeKernel()
        controller = self.make(kernel, dry_run=True)
        controller.apply(NetworkConditions(loss_pct=1))
        self.assertEqual(kernel.calls, [])
        self.assertIn("netem", controller.commands[0])

    def test_recover_restores_after_dead_owner(self):
        kernel = FakeKernel()
        controller = self.make(kernel)
        controller.apply(NetworkConditions(loss_pct=1))
        entry = json.loads(controller.journal.read_text())
        entry["owner_pid"] = 2 ** 22 + 12345
        controller.journal.write_text(json.dumps(entry))
        self.assertEqual(recover(self.state, kernel), [("eth1", "restored")])
        self.assertEqual(kernel.qdisc, kernel.clean)

    def test_scenario_stop_restores_every_controller(self):
        kernel = FakeKernel()
        runner = ScenarioRunner(BUILTIN_SCENARIOS["packet_loss"], [self.make(kernel)]).start()
        self.assertEqual(kernel.qdisc["kind"], "netem")
        runner.stop()
        self.assertEqual(kernel.qdisc, kernel.clean)


if __name__ == "__main__":
    unittest.main()
