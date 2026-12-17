"""Read and decision API over the ledger, for the web view.

Standard library only. `bundle` is also what `checkmate export` writes, so the
replay mode of the web view reads the same shape the live mode does.
"""

from __future__ import annotations

import json
import mimetypes
import re
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from checkmate_agents.brand import PRODUCT_NAME, TAGLINE
from checkmate_agents.charter import load_charter
from checkmate_agents.engine import Workspace
from checkmate_agents.gate import GateError, approval_status, approve, release, send_back, stop
from checkmate_agents.state import run_state

_LOCK = threading.Lock()


def charter_view(charter_path: str) -> dict:
    charter = load_charter(charter_path)
    return {
        "org": charter.org,
        "supervisor": charter.supervisor.model_dump(),
        "roles": [r.model_dump() for r in charter.roles],
    }


def bundle(ws: Workspace, run_id: str, *, check_approval: bool = True) -> dict:
    state = run_state(ws.ledger, run_id)
    status = approval_status(ws, run_id, record_void=check_approval) if check_approval else None
    if check_approval:
        state = run_state(ws.ledger, run_id)  # a void may have just been recorded
    events = ws.ledger.events(run_id)
    hashes = {e.payload["artifact"] for e in events if "artifact" in e.payload}
    hashes |= {e.payload["brief"] for e in events if "brief" in e.payload}
    folder = ws.packet_dir(run_id)
    packet = (
        {f.name: f.read_text() for f in sorted(folder.iterdir()) if f.is_file()}
        if folder.is_dir()
        else {}
    )
    artifacts = {h: ws.store.get_text(h) for h in hashes if ws.store.has(h)}
    return {
        "product": {"name": PRODUCT_NAME, "tagline": TAGLINE},
        "run_id": run_id,
        "charter": charter_view(state.charter_path),
        "state": {
            "status": state.status,
            "tasks": {k: asdict(v) for k, v in state.tasks.items()},
            "model_calls": state.model_calls,
            "input_tokens": state.input_tokens,
            "output_tokens": state.output_tokens,
            "cost_usd": round(state.cost_usd, 6),
            "latency_ms": state.latency_ms,
        },
        "approval": None
        if status is None
        else {
            "state": status.state,
            "reason": status.reason,
            "changed": status.changed,
            "approver": (status.approval or {}).get("approver"),
            "artifacts": (status.approval or {}).get("artifacts"),
        },
        "events": [asdict(e) for e in events],
        "artifacts": artifacts,
        "packet": packet,
        "ledger_ok": ws.ledger.verify().ok,
    }


_RUN = re.compile(r"^/api/runs/(run-\d{4})(/decision)?$")


def make_handler(workdir: Path, static_dir: Path | None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "checkmate"

        def log_message(self, format, *args):  # noqa: A002  keep the terminal quiet for demos
            return

        def _json(self, code: int, body) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _local_only(self) -> bool:
            """Refuse requests not addressed to this local server (DNS rebinding, CSRF)."""
            port = self.server.server_address[1]
            allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if self.headers.get("Host", "") not in allowed:
                self._json(403, {"error": "host not allowed"})
                return False
            origin = self.headers.get("Origin")
            if origin is not None and origin.removeprefix("http://") not in allowed:
                self._json(403, {"error": "origin not allowed"})
                return False
            return True

        def do_GET(self):
            if not self._local_only():
                return None
            path = self.path.split("?", 1)[0]
            if path == "/api/runs":
                with _LOCK:
                    ws = Workspace(workdir)
                    try:
                        runs = [
                            {"run_id": r, "status": run_state(ws.ledger, r).status}
                            for r in ws.ledger.runs()
                        ]
                    finally:
                        ws.close()
                return self._json(200, runs)
            m = _RUN.match(path)
            if m and not m.group(2):
                with _LOCK:
                    ws = Workspace(workdir)
                    try:
                        return self._json(200, bundle(ws, m.group(1)))
                    except KeyError as exc:
                        return self._json(404, {"error": str(exc)})
                    finally:
                        ws.close()
            return self._static(path)

        def do_POST(self):
            if not self._local_only():
                return None
            ctype = self.headers.get("Content-Type", "").split(";")[0].strip()
            if ctype != "application/json":
                return self._json(415, {"error": "Content-Type must be application/json"})
            m = _RUN.match(self.path)
            if not (m and m.group(2)):
                return self._json(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                return self._json(400, {"error": "bad Content-Length"})
            if not 0 <= length <= 64_000:
                return self._json(413, {"error": "body too large"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                return self._json(400, {"error": "body must be JSON"})
            if not isinstance(body, dict):
                return self._json(400, {"error": "body must be a JSON object"})
            run_id, decision = m.group(1), body.get("decision")
            who = str(body.get("by") or "reviewer")[:80]
            with _LOCK:
                ws = Workspace(workdir)
                try:
                    if decision == "approve":
                        approve(ws, run_id, who)
                    elif decision == "send_back":
                        note = str(body.get("note") or "").strip()
                        if not note:
                            return self._json(400, {"error": "a send-back needs a note"})
                        send_back(ws, run_id, str(body.get("task") or "scope"), note, who)
                    elif decision == "stop":
                        stop(ws, run_id, who, str(body.get("reason") or ""))
                    elif decision == "release":
                        release(ws, run_id)
                    else:
                        return self._json(400, {"error": "unknown decision"})
                    return self._json(200, bundle(ws, run_id))
                except (GateError, KeyError, LookupError) as exc:
                    return self._json(409, {"error": str(exc)})
                finally:
                    ws.close()

        def _static(self, path: str):
            if static_dir is None:
                return self._json(404, {"error": "not found"})
            rel = path.lstrip("/") or "index.html"
            target = (static_dir / rel).resolve()
            if not target.is_relative_to(static_dir.resolve()) or not target.is_file():
                target = static_dir / "index.html"
            if not target.is_file():
                return self._json(404, {"error": "build the web view first: see ui/README.md"})
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def serve(workdir: Path, port: int, static_dir: Path | None) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(workdir, static_dir))
