"""Zero-dependency local HTTP server for the Fresher Remote Job Finder dashboard."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from dashboard_builder import build_dashboard_html
from scam_filter import check_job_text
from storage import JobStore


def start_server(
    host: str,
    port: int,
    store: JobStore,
    config: dict[str, Any],
    refresh_callback: Callable[[], dict[str, Any]],
) -> None:
    def _meta() -> dict[str, Any]:
        lr = store.last_run() or {}
        return {
            "last_run_at": lr.get("run_at", ""),
            "source_stats": lr.get("stats", {}),
        }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            print(f"[server] {self.address_string()} - {fmt % args}")

        def _send_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            body = self.rfile.read(length).decode("utf-8", errors="ignore")
            return json.loads(body)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                html = build_dashboard_html(store.list_jobs(include_blocked=True), _meta(), is_live_server=True)
                raw = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path.startswith("/api/jobs"):
                self._send_json(200, {"jobs": store.list_jobs(include_blocked=True), "meta": _meta()})
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            try:
                if self.path == "/api/status":
                    data = self._read_json()
                    ok = store.set_status(str(data.get("id", "")), str(data.get("status", "new")))
                    self._send_json(200 if ok else 404, {"ok": ok})
                    return
                if self.path == "/api/refresh":
                    summary = refresh_callback()
                    self._send_json(200, {"summary": summary, "jobs": store.list_jobs(include_blocked=True), "meta": _meta()})
                    return
                if self.path == "/api/check-scam":
                    data = self._read_json()
                    res = check_job_text(
                        str(data.get("text", "")),
                        title=str(data.get("title", "")),
                        company=str(data.get("company", "")),
                        config=config,
                    )
                    self._send_json(200, res)
                    return
                self._send_json(404, {"error": "Not found"})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Dashboard server running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        server.server_close()
