"""Dashboard server. Binds to 127.0.0.1 only; writes need a per-start token.

Each experiment runs as its own `python -m ddlsim run` process, so stopping it
(SIGTERM) goes through the same restore path as the command line.
"""

import csv
import json
import re
import secrets
import signal
import subprocess
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from ..analysis.report import compare, generate, summary
from ..bench.runner import ExperimentConfig
from ..netem import BUILTIN_SCENARIOS

PAGE = Path(__file__).with_name("index.html")
_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
_DOWNLOADS = {"report.html": "text/html", "report.md": "text/markdown",
              "summary.csv": "text/csv", "summary.json": "application/json",
              "config.json": "application/json", "environment.json": "application/json"}


class App:
    def __init__(self, results):
        self.results = Path(results).resolve()
        self.results.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(24)
        self.processes = {}

    def run_dir(self, run_id):
        path = self.results / run_id
        if not _ID.match(run_id) or run_id.startswith(".") or not path.is_dir():
            raise KeyError("no such run")
        return path

    def status(self, path):
        try:
            status = json.loads((path / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            status = {"state": "starting"}
        process = self.processes.get(path.name)
        if status["state"] in ("running", "starting") and process and process.poll() is not None:
            status["state"] = "failed"
            status["errors"] = [(path / "console.log").read_text(errors="replace")[-1500:]]
        elif status["state"] == "completed" and process and process.poll() is None:
            status["state"] = "running"
            status["current"] = "writing reports"
        return status

    def runs(self):
        return [{"id": p.name, **self.status(p)}
                for p in sorted(self.results.iterdir(), reverse=True)
                if p.is_dir() and ((p / "status.json").exists() or p.name in self.processes)]

    def start(self, data):
        config = ExperimentConfig.from_dict(data)
        if any(p.poll() is None for p in self.processes.values()):
            raise ValueError("an experiment is already running")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        run_id = f"web-{stamp}-{secrets.token_hex(2)}"
        path = self.results / run_id
        path.mkdir()
        request = path / "request.json"
        request.write_text(json.dumps(data, indent=2), encoding="utf-8")
        with open(path / "console.log", "w", encoding="utf-8") as log:
            self.processes[run_id] = subprocess.Popen(
                [sys.executable, "-m", "ddlsim", "run", "--config", str(request), "--out",
                 str(path)], stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                cwd=Path(__file__).resolve().parents[2])
        return {"id": run_id, "name": config.name}

    def stop(self, run_id):
        process = self.processes.get(run_id)
        if not process or process.poll() is not None:
            raise ValueError("that experiment is not running")
        process.send_signal(signal.SIGTERM)
        return {"id": run_id, "stopping": True}

    def live(self, path, limit=240):
        """Latest samples of the scenario being measured (or the last one)."""
        files = sorted(path.glob("raw/*/rep*/samples.csv"), key=lambda p: p.stat().st_mtime)
        if not files:
            return {"scenario": None, "samples": []}
        with open(files[-1], encoding="utf-8") as source:
            rows = [r for r in csv.DictReader(source) if r.get("source") == "node0"]
        return {"scenario": files[-1].parents[1].name, "samples": rows[-limit:]}

    def shutdown(self):
        for process in self.processes.values():
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
                try:
                    process.wait(30)
                except subprocess.TimeoutExpired:
                    process.kill()


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, content_type="application/json", filename=None):
            if not isinstance(body, bytes):
                body = (body if isinstance(body, str) else json.dumps(body)).encode()
            self.send_response(code)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def local_host(self):
            host = self.headers.get("Host", "").rsplit(":", 1)[0]
            return host in ("127.0.0.1", "localhost")  # blocks DNS rebinding

        def handle_request(self, method):
            if not self.local_host():
                return self.reply(403, {"error": "forbidden host"})
            parts = [p for p in urlparse(self.path).path.split("/") if p]
            try:
                if method == "GET":
                    return self.get(parts)
                if not secrets.compare_digest(self.headers.get("X-DDLSim-Token", ""), app.token):
                    return self.reply(403, {"error": "missing or wrong token"})
                length = int(self.headers.get("Content-Length", 0))
                if not 0 <= length <= 65536:
                    return self.reply(413, {"error": "request too large"})
                data = json.loads(self.rfile.read(length) or "{}")
                if parts == ["api", "runs"]:
                    return self.reply(201, app.start(data))
                if len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] == "stop":
                    return self.reply(200, app.stop(parts[2]))
                return self.reply(404, {"error": "not found"})
            except KeyError as exc:
                return self.reply(404, {"error": str(exc)})
            except (ValueError, TypeError, OSError) as exc:
                return self.reply(400, {"error": str(exc)})

        def get(self, parts):
            if not parts:
                return self.reply(200, PAGE.read_text(encoding="utf-8").replace(
                    "__TOKEN__", app.token), "text/html")
            if parts == ["api", "scenarios"]:
                return self.reply(200, [s.to_dict() for s in BUILTIN_SCENARIOS.values()])
            if parts == ["api", "runs"]:
                return self.reply(200, app.runs())
            if parts[:2] == ["api", "compare"] and len(parts) == 4:
                return self.reply(200, compare(app.run_dir(parts[2]), app.run_dir(parts[3])))
            if len(parts) == 4 and parts[:2] == ["api", "runs"]:
                path = app.run_dir(parts[2])
                if parts[3] == "live":
                    return self.reply(200, app.live(path))
                if parts[3] == "summary":
                    return self.reply(200, summary(path))
                if parts[3] in _DOWNLOADS:
                    if parts[3].startswith(("report", "summary")) and not (path / parts[3]).exists():
                        generate(path)
                    return self.reply(200, (path / parts[3]).read_bytes(), _DOWNLOADS[parts[3]],
                                      f"{path.name}-{parts[3]}")
            return self.reply(404, {"error": "not found"})

        def do_GET(self):
            self.handle_request("GET")

        def do_POST(self):
            self.handle_request("POST")

    return Handler


def serve(port, results):
    app = App(results)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    print(f"Dashboard: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    finally:
        app.shutdown()
        server.server_close()
