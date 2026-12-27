"""Periodic throughput, drop, CPU and memory samples, written to CSV."""

import csv
import threading
import time

from .counters import read_counters

COLUMNS = ("time", "elapsed_s", "source", "rx_bytes", "tx_bytes", "rx_mbit_s", "tx_mbit_s",
           "rx_dropped", "tx_dropped", "qdisc_drops", "cpu_pct", "mem_used_mb")


def _cpu_times():
    with open("/proc/stat", encoding="ascii") as source:
        values = [int(v) for v in source.readline().split()[1:9]]
    return sum(values), values[3] + values[4]  # total, idle + iowait


def _memory_used_mb():
    info = {}
    with open("/proc/meminfo", encoding="ascii") as source:
        for line in source:
            key, value = line.split(":")
            info[key] = int(value.split()[0])
    return (info["MemTotal"] - info["MemAvailable"]) / 1024


class Sampler:
    """sources: {name: (net_dev_path, interface, NetemController or None)}."""

    def __init__(self, sources, path, interval=0.5):
        if interval < 0.05:
            raise ValueError("interval must be at least 0.05 seconds")
        self.sources, self.path, self.interval = sources, path, interval
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        previous, cpu_previous = {}, _cpu_times()
        start = time.monotonic()
        with open(self.path, "w", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, COLUMNS)
            writer.writeheader()
            while True:
                stopping = self._stop.wait(self.interval)
                now, cpu = time.monotonic(), _cpu_times()
                total, idle = cpu[0] - cpu_previous[0], cpu[1] - cpu_previous[1]
                cpu_previous = cpu
                busy = round(100 * (1 - idle / total), 1) if total else ""
                for name, (net_dev, interface, controller) in self.sources.items():
                    try:
                        counters = read_counters(net_dev)[interface]
                        drops = controller.statistics().get("drops", "") if controller else ""
                    except (OSError, KeyError, RuntimeError, ValueError):
                        continue
                    last_time, last = previous.get(name, (start, None))
                    previous[name] = (now, counters)
                    rate = {key: round((counters[f"{key}_bytes"] - last[f"{key}_bytes"]) * 8
                                       / (now - last_time) / 1e6, 4) if last else ""
                            for key in ("rx", "tx")}
                    writer.writerow({
                        "time": round(time.time(), 3), "elapsed_s": round(now - start, 3),
                        "source": name, "rx_bytes": counters["rx_bytes"],
                        "tx_bytes": counters["tx_bytes"], "rx_mbit_s": rate["rx"],
                        "tx_mbit_s": rate["tx"], "rx_dropped": counters["rx_dropped"],
                        "tx_dropped": counters["tx_dropped"], "qdisc_drops": drops,
                        "cpu_pct": busy, "mem_used_mb": round(_memory_used_mb(), 1)})
                target.flush()
                if stopping:
                    return

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(30)
