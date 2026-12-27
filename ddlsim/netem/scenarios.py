"""Named fault scenarios: a timeline of conditions that can be started and stopped."""

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .conditions import NetworkConditions


@dataclass(frozen=True)
class Scenario:
    name: str
    steps: tuple  # ((duration_seconds, NetworkConditions), ...)
    description: str = ""

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or not str(data.get("name", "")).replace("_", "").replace(
                "-", "").isalnum():
            raise ValueError("a scenario needs a name made of letters, digits, _ or -")
        if "steps" in data:
            steps = tuple((float(s["duration_s"]), NetworkConditions.from_dict(s.get("conditions", {})))
                          for s in data["steps"])
        else:
            steps = ((0.0, NetworkConditions.from_dict(data.get("conditions", {}))),)
        if not steps or any(not 0 <= duration <= 86400 for duration, _ in steps):
            raise ValueError("scenario steps need durations between 0 and 86400 seconds")
        return cls(data["name"], steps, data.get("description", ""))

    def to_dict(self):
        return {"name": self.name, "description": self.description,
                "steps": [{"duration_s": d, "conditions": c.to_dict()} for d, c in self.steps]}

    @property
    def conditions(self):
        """Conditions of a static (single step) scenario, else of its first step."""
        return self.steps[0][1]


def _static(name, description, **conditions):
    return Scenario(name, ((0.0, NetworkConditions(**conditions)),), description)


BUILTIN_SCENARIOS = {s.name: s for s in (
    _static("baseline", "No injected faults"),
    _static("high_latency", "50 ms one-way delay per node", latency_ms=50),
    _static("jitter", "30 ms delay, 10 ms jitter", latency_ms=30, jitter_ms=10),
    _static("packet_loss", "2% random loss", loss_pct=2),
    _static("corruption", "1% corrupted packets", corrupt_pct=1),
    _static("duplication", "2% duplicated packets", duplicate_pct=2),
    _static("reordering", "25% of packets skip a 20 ms delay", latency_ms=20, reorder_pct=25),
    _static("limited_bandwidth", "20 Mbit/s egress limit", rate_mbit=20),
    _static("combined", "30 ms delay, 5 ms jitter, 1% loss, 50 Mbit/s",
            latency_ms=30, jitter_ms=5, loss_pct=1, rate_mbit=50),
    Scenario("outage_recovery", ((3.0, NetworkConditions()), (2.0, NetworkConditions(down=True)),
                                 (3.0, NetworkConditions())), "Link down for 2 s, then back"),
)}


def load_scenario(name_or_path):
    if name_or_path in BUILTIN_SCENARIOS:
        return BUILTIN_SCENARIOS[name_or_path]
    path = Path(name_or_path)
    if not path.is_file():
        raise ValueError(f"unknown scenario: {name_or_path}")
    return Scenario.from_dict(json.loads(path.read_text(encoding="utf-8")))


class ScenarioRunner:
    """Run a scenario on several controllers in a background thread."""

    def __init__(self, scenario, controllers):
        self.scenario = scenario
        self.controllers = list(controllers)
        self.events = []
        self.error = None
        self._stop = threading.Event()
        self._applied = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        try:
            for duration, conditions in self.scenario.steps:
                for controller in self.controllers:
                    controller.apply(conditions)
                self.events.append({"time": time.time(), "conditions": conditions.to_dict()})
                self._applied.set()
                # Duration 0 holds the step until stop() is called.
                if self._stop.wait(duration or None):
                    break
        except Exception as exc:  # reported to the caller by stop()
            self.error = exc
        finally:
            self._applied.set()
            for controller in self.controllers:
                controller.restore()
            self.events.append({"time": time.time(), "event": "restored"})

    def start(self):
        self._thread.start()
        self._applied.wait(30)
        if self.error:
            self.stop()
        return self

    def wait(self):
        self._thread.join()

    def stop(self):
        self._stop.set()
        self._thread.join(30)
        if self.error:
            raise self.error

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
