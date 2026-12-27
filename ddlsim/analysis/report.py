"""Turn raw run files into summary.csv/json, charts, report.md and report.html."""

import base64
import csv
import html
import json
from pathlib import Path

from .stats import summarize

METRICS = (  # key, label, unit
    ("rtt_ms", "Round-trip latency", "ms"),
    ("jitter_ms", "Jitter (mean consecutive RTT difference)", "ms"),
    ("ping_loss_pct", "Ping loss (round trip)", "%"),
    ("throughput_mbit_s", "TCP goodput", "Mbit/s"),
    ("step_ms", "DDP training step time", "ms"),
    ("task_s", "DDP measured steps total", "s"),
    ("cpu_s", "DDP CPU time per rank", "s"),
    ("max_rss_mb", "DDP peak memory per rank", "MB"),
    ("utilization_pct", "Link utilisation (goodput / configured rate)", "%"),
)


def _read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def collect(run_dir):
    """{scenario: {metric: [raw values pooled over repetitions]}}"""
    run_dir = Path(run_dir)
    config = _read(run_dir / "config.json")
    if config is None:
        raise ValueError(f"{run_dir} is not a run directory (no config.json)")
    result = {}
    for scenario in config["scenarios"]:
        name, steps = scenario["name"], scenario["steps"]
        values = {key: [] for key, _, _ in METRICS}
        rate = steps[0]["conditions"].get("rate_mbit") if len(steps) == 1 else 0
        for rep in sorted((run_dir / "raw" / name).glob("rep*")):
            ping = _read(rep / "ping.json")
            if ping:
                values["rtt_ms"] += [r["rtt_ms"] for r in ping["replies"]]
                values["jitter_ms"].append(ping["jitter_ms"])
                values["ping_loss_pct"].append(ping["loss_pct"])
            throughput = _read(rep / "throughput.json")
            if throughput and throughput.get("mbit_s") is not None:
                values["throughput_mbit_s"].append(throughput["mbit_s"])
                if rate:
                    values["utilization_pct"].append(100 * throughput["mbit_s"] / rate)
            ddp = _read(rep / "ddp.json")
            if ddp and ddp["succeeded"]:
                ranks = [n["result"] for n in ddp["nodes"].values()]
                values["step_ms"] += ranks[0]["step_ms"]
                values["task_s"].append(sum(ranks[0]["step_ms"]) / 1000)
                values["cpu_s"] += [r["cpu_s"] for r in ranks]
                values["max_rss_mb"] += [r["max_rss_mb"] for r in ranks]
        result[name] = values
    return result


def summary(run_dir):
    return {scenario: {metric: summarize(values) for metric, values in metrics.items()}
            for scenario, metrics in collect(run_dir).items()}


def change_pct(value, base):
    return None if value is None or not base else 100 * (value - base) / base


def compare(run_a, run_b):
    """Median of every shared scenario metric in two runs."""
    a, b = summary(run_a), summary(run_b)
    rows = []
    for scenario in [s for s in a if s in b]:
        for key, _, unit in METRICS:
            first, second = a[scenario][key]["median"], b[scenario][key]["median"]
            if first is not None and second is not None:
                rows.append({"scenario": scenario, "metric": key, "unit": unit, "a": first,
                             "b": second, "change_pct": change_pct(second, first)})
    return rows


def _number(value):
    if value is None:
        return "-"
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.3g}"


def _tables(data):
    """[(title, header, rows)] shared by the Markdown and HTML reports."""
    tables = []
    for key, label, unit in METRICS:
        base = data.get("baseline", {}).get(key, {}).get("median")
        rows = []
        for scenario, metrics in data.items():
            s = metrics[key]
            if not s["count"]:
                continue
            delta = change_pct(s["median"], base) if scenario != "baseline" else None
            rows.append([scenario, str(s["count"]),
                         *[_number(s[k]) for k in ("mean", "median", "p95", "p99")],
                         "-" if delta is None else f"{delta:+,.0f}%"])
        if rows:
            tables.append((f"{label} ({unit})",
                           ["Scenario", "n", "Mean", "Median", "P95", "P99",
                            "Median vs baseline"], rows))
    return tables


def _series(run_dir, scenario):
    """Time series of the first repetition: ping RTT and node0 transmit rate."""
    rep = Path(run_dir) / "raw" / scenario / "rep1"
    ping = _read(rep / "ping.json")
    rtt = []
    if ping and ping["replies"] and ping["replies"][0]["time"]:
        start = ping["replies"][0]["time"]
        rtt = [(r["time"] - start, r["rtt_ms"]) for r in ping["replies"]]
    rate = []
    if (rep / "samples.csv").is_file():
        with open(rep / "samples.csv", encoding="utf-8") as source:
            rate = [(float(r["elapsed_s"]), float(r["tx_mbit_s"])) for r in csv.DictReader(source)
                    if r["source"] == "node0" and r["tx_mbit_s"]]
    return rtt, rate


def charts(run_dir, data):
    """PNG charts; returns [] when Matplotlib is not installed."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
    except ImportError:
        return []
    target = Path(run_dir) / "charts"
    target.mkdir(exist_ok=True)
    paths = []

    def save(figure, name):
        path = target / f"{name}.png"
        figure.savefig(path, dpi=110, bbox_inches="tight")
        plt.close(figure)
        paths.append(path)

    for key, label, unit in METRICS[:5]:
        names = [s for s in data if data[s][key]["count"]]
        if not names:
            continue
        figure, axis = plt.subplots(figsize=(8, 4))
        width = 0.4
        positions = range(len(names))
        axis.bar([p - width / 2 for p in positions], [data[s][key]["median"] for s in names],
                 width, label="median")
        axis.bar([p + width / 2 for p in positions], [data[s][key]["p95"] for s in names],
                 width, label="P95")
        axis.set_xticks(list(positions), names, rotation=20, ha="right")
        axis.set_ylabel(unit)
        axis.set_title(label)
        if key in ("rtt_ms", "throughput_mbit_s", "step_ms"):
            axis.set_yscale("log")
            axis.set_ylabel(f"{unit} (log scale)")
        axis.legend()
        save(figure, key)
    series = {name: _series(run_dir, name) for name in data}
    for index, (name, label, unit) in enumerate((("latency_over_time", "Ping RTT", "ms"),
                                                 ("throughput_over_time", "node0 transmit rate",
                                                  "Mbit/s"))):
        figure, axis = plt.subplots(figsize=(8, 4))
        for scenario, both in series.items():
            if both[index]:
                axis.plot(*zip(*both[index]), label=scenario, linewidth=1)
        axis.set_xlabel("seconds since start of measurement")
        axis.set_ylabel(f"{unit} (symlog)")
        axis.set_yscale("symlog")
        axis.set_title(f"{label} over time (repetition 1)")
        if axis.lines:
            axis.legend(fontsize=8)
            save(figure, name)
        else:
            plt.close(figure)
    return paths


def generate(run_dir):
    """(Re)build every derived file from raw data. Returns the report paths."""
    run_dir = Path(run_dir)
    data = summary(run_dir)
    config, env = _read(run_dir / "config.json"), _read(run_dir / "environment.json") or {}
    (run_dir / "summary.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    with open(run_dir / "summary.csv", "w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(["scenario", "metric", "count", "mean", "median", "p95", "p99", "min",
                         "max", "stdev"])
        for scenario, metrics in data.items():
            for key, stats in metrics.items():
                if stats["count"]:
                    writer.writerow([scenario, key, *stats.values()])
    images = charts(run_dir, data)
    tables = _tables(data)
    title = f"DDLSim-Lab results: {config['name']}"
    method = [f"{config['nodes']} nodes, {config['repetitions']} repetitions per scenario, "
              f"seed {config['seed']}.",
              *[f"{key}: {value}" for key, value in env.items() if value is not None]]
    conditions = [[s["name"], s.get("description", "")] for s in config["scenarios"]]

    lines = [f"# {title}", "", "## Environment and method", ""]
    lines += [f"- {item}" for item in method]
    lines += ["", "## Scenarios (applied to each node's egress)", "", "| Scenario | Conditions |",
              "| --- | --- |", *[f"| {a} | {b} |" for a, b in conditions]]
    for heading, header, rows in tables:
        lines += ["", f"## {heading}", "", "| " + " | ".join(header) + " |",
                  "|" + " --- |" * len(header), *["| " + " | ".join(r) + " |" for r in rows]]
    if images:
        lines += ["", "## Charts", "",
                  *[f"![{p.stem}](charts/{p.name})\n" for p in images]]
    (run_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    esc = html.escape
    parts = ["<!doctype html><meta charset='utf-8'><title>", esc(title), "</title><style>",
             "body{font:15px system-ui;max-width:900px;margin:2em auto;padding:0 1em}"
             "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 10px}"
             "img{max-width:100%}</style>", f"<h1>{esc(title)}</h1><ul>",
             *[f"<li>{esc(item)}</li>" for item in method], "</ul>"]
    for heading, header, rows in [("Scenarios", ["Scenario", "Conditions"], conditions), *tables]:
        parts.append(f"<h2>{esc(heading)}</h2><table><tr>"
                     + "".join(f"<th>{esc(h)}</th>" for h in header) + "</tr>"
                     + "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>"
                               for r in rows) + "</table>")
    for path in images:
        encoded = base64.b64encode(path.read_bytes()).decode()
        parts.append(f"<p><img alt='{esc(path.stem)}' src='data:image/png;base64,{encoded}'></p>")
    (run_dir / "report.html").write_text("".join(parts), encoding="utf-8")
    return [run_dir / "report.md", run_dir / "report.html"]
