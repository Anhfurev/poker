"""Emergency exit when scraped UI text suggests moderation / captcha."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


def _haystack(state: dict[str, Any]) -> str:
    parts: list[str] = []
    for w in state.get("warnings") or []:
        parts.append(str(w))
    for s in state.get("table_summary") or []:
        parts.append(str(s))
    parts.append(str(state.get("page_title", "") or ""))
    parts.append(str(state.get("status", "") or ""))
    return " ".join(parts).casefold()


def panic_check_and_abort(state: dict[str, Any], config: dict[str, Any]) -> bool:
    """Return True if process exited. Respects ``panic_button_mode``."""
    if not bool(config.get("panic_button_mode", False)):
        return False
    needles = config.get("panic_text_needles")
    if not isinstance(needles, list) or not needles:
        needles = ["captcha", "manual review", "moderator", "security check", "verify you are human"]
    hay = _haystack(state)
    hit = None
    for raw in needles:
        n = str(raw).strip().casefold()
        if n and n in hay:
            hit = raw
            break
    if hit is None:
        return False

    msg = {
        "text": f"Poker advisor PANIC: matched {hit!r} in scraped table context. Exiting process.",
        "matched": str(hit),
        "url": str(state.get("table_url", "")),
    }
    wh = str(config.get("panic_webhook_url") or "").strip()
    if wh.startswith("http"):
        try:
            req = urllib.request.Request(
                wh,
                data=json.dumps(msg).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=6.0)
        except (urllib.error.URLError, OSError, ValueError):
            pass
    print(msg["text"], file=sys.stderr, flush=True)
    os._exit(int(config.get("panic_exit_code", 2)))
