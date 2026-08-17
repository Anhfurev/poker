"""Local dashboard: serve web/ and publish scraped table state to status.json."""

from __future__ import annotations

import json
import queue
import shutil
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

_WEB_ROOT = Path(__file__).resolve().parent / "web"
_STATUS_PATH = _WEB_ROOT / "status.json"
_SERVER: ThreadingHTTPServer | None = None
_STATUS_LOCK = threading.Lock()
_STATUS_SEQ_LOCK = threading.Lock()
_STATUS_SEQ = 0
_STATUS_PAYLOAD: dict[str, Any] = {}
_STATUS_SUBSCRIBERS: set[queue.Queue[str]] = set()


def web_root() -> Path:
    return _WEB_ROOT


def status_path() -> Path:
    return _STATUS_PATH


def _broadcast_status(message: str) -> None:
    dead: list[queue.Queue[str]] = []
    for sub in _STATUS_SUBSCRIBERS:
        try:
            sub.put_nowait(message)
        except queue.Full:
            dead.append(sub)
    for sub in dead:
        _STATUS_SUBSCRIBERS.discard(sub)


def publish_status(payload: dict[str, Any]) -> None:
    global _STATUS_PAYLOAD, _STATUS_SEQ
    _WEB_ROOT.mkdir(parents=True, exist_ok=True)
    out = dict(payload)
    with _STATUS_SEQ_LOCK:
        _STATUS_SEQ += 1
        out["status_seq"] = int(_STATUS_SEQ)
    out["updated_at"] = datetime.now(timezone.utc).isoformat()
    try:
        message = json.dumps(out, separators=(",", ":"))
    except (ValueError, TypeError):
        out = {
            "status": "Could not serialize status JSON.",
            "warnings": list(payload.get("warnings") or []),
            "updated_at": out["updated_at"],
            "status_seq": out.get("status_seq"),
        }
        message = json.dumps(out, separators=(",", ":"))
    with _STATUS_LOCK:
        _STATUS_PAYLOAD = dict(out)
    disk_body = json.dumps(out, indent=2, allow_nan=False) + "\n"
    _STATUS_PATH.write_text(disk_body, encoding="utf-8")
    _broadcast_status(message)


def _hydrate_status_payload_from_disk() -> None:
    global _STATUS_PAYLOAD
    if not _STATUS_PATH.is_file():
        return
    try:
        data = json.loads(_STATUS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return
    if isinstance(data, dict):
        with _STATUS_LOCK:
            _STATUS_PAYLOAD = dict(data)


def start_dashboard_server(port: int, *, config_path: str | Path | None = None) -> str:
    del config_path  # unused; kept for main.py compatibility
    global _SERVER
    url = f"http://127.0.0.1:{port}/"
    if _SERVER is not None:
        return url

    _WEB_ROOT.mkdir(parents=True, exist_ok=True)
    if not _STATUS_PATH.exists():
        publish_status(
            {
                "table_url": "",
                "status": "Waiting for python main.py …",
                "my_cards": [],
                "board": [],
                "pot": 0.0,
                "to_call": 0.0,
                "balance": 0.0,
                "warnings": [],
                "notes": ["Open this page while main.py is running."],
            }
        )
    else:
        _hydrate_status_payload_from_disk()

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(_WEB_ROOT), **kwargs)

        def copyfile(self, source: Any, outputfile: Any) -> None:
            try:
                shutil.copyfileobj(source, outputfile)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

        def handle(self) -> None:
            try:
                super().handle()
            except (ConnectionResetError, BrokenPipeError, TimeoutError):
                pass

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/status.json", "/api/dashboard-status"):
                with _STATUS_LOCK:
                    body = json.dumps(_STATUS_PAYLOAD, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                return
            super().do_GET()

        def log_message(self, format: str, *args: Any) -> None:
            pass

    _SERVER = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=_SERVER.serve_forever, daemon=True)
    thread.start()
    return url
