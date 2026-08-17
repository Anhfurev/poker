"""Session bankroll guardrails from scraped hero balance vs session anchor."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

_STATE_PATH = Path(__file__).resolve().parent / "data" / "session_limits.json"


def _load() -> dict[str, Any]:
    if not _STATE_PATH.is_file():
        return {}
    try:
        data = json.loads(_STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict[str, Any]) -> None:
    _STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _STATE_PATH.with_suffix(".json.tmp")
    data = dict(data)
    data["updated_at"] = time.time()
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(_STATE_PATH)


def evaluate_session_lock(balance: float, config: dict[str, Any]) -> dict[str, Any]:
    """Return ``locked``, ``message``, ``delta_mnt`` vs session anchor (scraped currency units)."""
    out: dict[str, Any] = {"locked": False, "message": "", "delta_mnt": 0.0, "anchor_mnt": None}
    if not bool(config.get("session_limits_enabled", False)):
        return out

    loss_lim = float(config.get("stop_loss_limit_mnt", 0.0) or 0.0)
    win_lim = float(config.get("win_goal_limit_mnt", 0.0) or 0.0)
    if loss_lim <= 0 and win_lim <= 0:
        return out

    state = _load()
    if bool(state.get("locked")):
        msg = str(state.get("lock_message") or "SESSION LOCKED — step away from the table.")
        out["locked"] = True
        out["message"] = msg
        out["anchor_mnt"] = state.get("anchor_balance")
        try:
            out["delta_mnt"] = float(balance) - float(state.get("anchor_balance") or balance)
        except (TypeError, ValueError):
            out["delta_mnt"] = 0.0
        return out

    if balance <= 1e-6:
        return out

    anchor = state.get("anchor_balance")
    if anchor is None:
        state["anchor_balance"] = float(balance)
        state["locked"] = False
        _save(state)
        out["anchor_mnt"] = float(balance)
        out["delta_mnt"] = 0.0
        return out

    try:
        anchor_f = float(anchor)
    except (TypeError, ValueError):
        anchor_f = float(balance)
        state["anchor_balance"] = anchor_f
        _save(state)

    delta = float(balance) - anchor_f
    out["anchor_mnt"] = anchor_f
    out["delta_mnt"] = delta

    if loss_lim > 0 and delta <= -loss_lim - 1e-6:
        msg = (
            "SYSTEM LOCKED — STOP LOSS HIT. "
            f"Scraped stack moved ~{delta:,.0f} vs session start. Go to the gym / reset before you reload."
        )
        state["locked"] = True
        state["lock_message"] = msg
        _save(state)
        out["locked"] = True
        out["message"] = msg
        return out

    if win_lim > 0 and delta >= win_lim + 1e-6:
        msg = (
            "SESSION WIN GOAL — EXIT AND CASH OUT. "
            f"Scraped stack is up ~{delta:,.0f} vs session start; book the win before variance or scrutiny bites."
        )
        state["locked"] = True
        state["lock_message"] = msg
        _save(state)
        out["locked"] = True
        out["message"] = msg
        return out

    return out


def reset_session_lock(*, new_anchor: float | None = None) -> None:
    """Clear stop-loss / win-goal lock so the advisor runs again."""
    data: dict[str, Any] = {"locked": False, "lock_message": ""}
    if new_anchor is not None and new_anchor > 0:
        data["anchor_balance"] = float(new_anchor)
    _save(data)


def main_cli() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Session stop-loss / win-goal lock state")
    ap.add_argument("--reset", action="store_true", help="Clear lock (advisor works again)")
    ap.add_argument("--status", action="store_true", help="Show current lock file")
    ap.add_argument(
        "--anchor",
        type=float,
        default=None,
        help="With --reset, set session start balance to your current stack",
    )
    args = ap.parse_args()
    if args.reset:
        reset_session_lock(new_anchor=args.anchor)
        print("Session lock cleared. Restart main.py if it is already running.")
        return 0
    print(json.dumps(_load(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
