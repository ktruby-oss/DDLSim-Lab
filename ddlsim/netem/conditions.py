"""Validated description of the faults to apply to one interface (egress)."""

import math
from dataclasses import asdict, dataclass, fields

_PERCENT = ("loss_pct", "corrupt_pct", "duplicate_pct", "reorder_pct")


@dataclass(frozen=True)
class NetworkConditions:
    """All values are applied on egress. Zero means the fault is off."""

    latency_ms: float = 0.0
    jitter_ms: float = 0.0
    loss_pct: float = 0.0
    corrupt_pct: float = 0.0
    duplicate_pct: float = 0.0
    reorder_pct: float = 0.0
    rate_mbit: float = 0.0
    down: bool = False  # Outage: every packet is dropped until restored.
    limit: int = 10000  # netem queue length in packets.

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name == "down":
                if not isinstance(value, bool):
                    raise ValueError("down must be true or false")
            elif (isinstance(value, bool) or not isinstance(value, (int, float))
                  or not math.isfinite(value) or value < 0):
                raise ValueError(f"{field.name} must be a finite number >= 0")
        for name in _PERCENT:
            if getattr(self, name) > 100:
                raise ValueError(f"{name} must be between 0 and 100")
        if self.jitter_ms and not self.latency_ms:
            raise ValueError("jitter_ms requires latency_ms")
        if self.reorder_pct and not self.latency_ms:
            raise ValueError("reorder_pct requires latency_ms")
        if self.latency_ms > 60000 or self.jitter_ms > 60000:
            raise ValueError("latency_ms and jitter_ms must be at most 60000")
        if type(self.limit) is not int or self.limit < 1:
            raise ValueError("limit must be a positive integer")

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError("conditions must be an object")
        unknown = set(data) - {field.name for field in fields(cls)}
        if unknown:
            raise ValueError(f"unknown condition(s): {', '.join(sorted(unknown))}")
        return cls(**data)

    def to_dict(self):
        return asdict(self)

    @property
    def is_clean(self):
        return not self.down and not any(
            getattr(self, name) for name in ("latency_ms", "rate_mbit", *_PERCENT))

    def netem_args(self):
        """Arguments that follow `tc qdisc ... netem`."""
        args = ["limit", str(self.limit)]
        if self.down:
            return args + ["loss", "100%"]
        if self.latency_ms:
            args += ["delay", f"{self.latency_ms:g}ms"]
            if self.jitter_ms:
                args += [f"{self.jitter_ms:g}ms", "distribution", "normal"]
        for keyword, value in (("loss", self.loss_pct), ("corrupt", self.corrupt_pct),
                               ("duplicate", self.duplicate_pct), ("reorder", self.reorder_pct)):
            if value:
                args += [keyword, f"{value:g}%"]
        if self.rate_mbit:
            args += ["rate", f"{self.rate_mbit:g}mbit"]
        return args
