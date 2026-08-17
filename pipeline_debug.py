"""Bounded, JSON-safe decision trace for the live loop (dashboard + low-noise terminal).

Not a line-by-line profiler: records **milestones** (vision → engine → guards) so mismatches
like ``CHECK`` at low equity with ``to_call=0`` are obvious without flooding logs.
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from typing import Any

_lock = threading.RLock()
_trace: deque[dict[str, Any]] = deque(maxlen=80)
_active = False


def _jsonable(v: Any) -> Any:
    try:
        json.dumps(v)
        return v
    except (TypeError, ValueError):
        if isinstance(v, (list, tuple)):
            return [_jsonable(x) for x in v[:24]]
        if isinstance(v, dict):
            return {str(k): _jsonable(val) for k, val in list(v.items())[:32]}
        return repr(v)[:400]


def trace_begin(config: dict[str, Any] | None) -> None:
    """Start a fresh trace for this tick (no-op if ``pipeline_debug_enabled`` is false)."""
    global _trace, _active
    cfg = config or {}
    if not bool(cfg.get("pipeline_debug_enabled", False)):
        with _lock:
            _active = False
            _trace = deque(maxlen=80)
        return
    try:
        mx = int(cfg.get("pipeline_debug_max_steps", 120))
    except (TypeError, ValueError):
        mx = 120
    mx = max(16, min(mx, 400))
    with _lock:
        _trace = deque(maxlen=mx)
        _active = True
    trace_append("tick", "iteration start", source="pipeline_debug")


def trace_append(step: str, message: str, **fields: Any) -> None:
    """Append one row; silently no-ops when tracing is off or on failure (never raises)."""
    try:
        with _lock:
            if not _active:
                return
            row: dict[str, Any] = {
                "ts": time.strftime("%H:%M:%S", time.localtime()),
                "mono_ms": round(time.perf_counter() * 1000.0, 1),
                "step": str(step)[:80],
                "message": str(message)[:500],
            }
            for k, v in fields.items():
                row[str(k)[:64]] = _jsonable(v)
            _trace.append(row)
    except Exception:
        pass


def trace_snapshot() -> list[dict[str, Any]]:
    with _lock:
        return list(_trace)


def trace_active() -> bool:
    with _lock:
        return _active
