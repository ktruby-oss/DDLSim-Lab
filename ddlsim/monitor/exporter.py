"""Prometheus exporter for interface counters and experiment results (stdlib only)."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .counters import FIELDS, read_counters

RESULT_METRICS = ("rtt_ms", "ping_loss_pct", "throughput_mbit_s", "step_ms", "jitter_ms")


def _label(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render(results=None, net_dev="/proc/net/dev"):
    """Prometheus text exposition of the current counters and saved summaries."""
    interfaces = read_counters(net_dev)
    lines = []
    for field in FIELDS:
        name = f"ddlsim_interface_{field}_total"
        lines.append(f"# TYPE {name} counter")
        lines += [f'{name}{{interface="{_label(i)}"}} {c[field]}' for i, c in interfaces.items()]
    if results:
        series = {"median": [], "p95": [], "p99": []}
        for path in sorted(Path(results).glob("*/summary.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                for scenario, metrics in data.items():
                    for metric in RESULT_METRICS:
                        for stat, out in series.items():
                            value = metrics.get(metric, {}).get(stat)
                            if value is not None:
                                out.append(
                                    f'ddlsim_result_{stat}{{run="{_label(path.parent.name)}",'
                                    f'scenario="{_label(scenario)}",metric="{metric}"}} '
                                    f"{float(value)}")
            except (OSError, ValueError, AttributeError):
                continue  # a run that is still being written
        for stat, out in series.items():
            lines += [f"# TYPE ddlsim_result_{stat} gauge", *out]
    return "\n".join(lines) + "\n"


def make_server(host, port, results=None, net_dev="/proc/net/dev"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.split("?")[0] != "/metrics":
                self.send_error(404)
                return
            body = render(results, net_dev).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((host, port), Handler)
