#!/usr/bin/env python3
"""Scrape poker table HTML/DOM → publish to local dashboard (no solver / no advice)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from dashboard import publish_status, start_dashboard_server
from env_setup import load_project_env
from vision import bootstrap_selectors_if_needed, load_config, parse_table_state

ROOT = Path(__file__).resolve().parent


def build_status_payload(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "table_url": str(state.get("table_url") or ""),
        "page_title": str(state.get("page_title") or ""),
        "status": str(state.get("status") or ""),
        "player_count": int(state.get("player_count") or 0),
        "players": state.get("players") or [],
        "all_in_players": state.get("all_in_players") or [],
        "my_cards": state.get("my_cards") or [],
        "board": state.get("board") or [],
        "board_pattern_slots": state.get("board_pattern_slots") or [],
        "board_pattern_meta": state.get("board_pattern_meta") or [],
        "board_slots": int(state.get("board_slots") or 0),
        "pot": float(state.get("pot") or 0.0),
        "to_call": float(state.get("to_call") or 0.0),
        "balance": float(state.get("balance") or 0.0),
        "hero_username": str(state.get("hero_username") or ""),
        "hero_seat_index": state.get("hero_seat_index"),
        "hero_seat_number": state.get("hero_seat_number"),
        "dealer": state.get("dealer") or {},
        "table_summary": state.get("table_summary") or [],
        "warnings": state.get("warnings") or [],
        "price_audit": state.get("price_audit"),
        "pilot": state.get("pilot") or {},
        "notes": list(state.get("table_summary") or [])[-12:],
    }


def resolve_config_path(arg: str) -> Path:
    p = Path(arg)
    return p if p.is_absolute() else ROOT / p


def main() -> int:
    ap = argparse.ArgumentParser(description="Table vision scraper → local dashboard")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    config_path = resolve_config_path(args.config)
    load_project_env(ROOT)
    config = load_config(config_path)
    config = bootstrap_selectors_if_needed(config, config_path)

    port = int(config.get("dashboard_port", 8765))
    if bool(config.get("dashboard_enabled", True)):
        print(f"Dashboard: {start_dashboard_server(port, config_path=config_path)}", flush=True)

    interval = float(config.get("loop_interval_sec", 0.35))
    debug = bool(args.debug or config.get("debug", False))
    print(f"Vision loop started (interval={interval}s)", flush=True)

    while True:
        t0 = time.perf_counter()
        try:
            config = load_config(config_path)
            state = parse_table_state(config, debug=debug, config_path=config_path)
            publish_status(build_status_payload(state))
            for w in state.get("warnings") or []:
                print(f"WARN: {w}", flush=True)
            mc = state.get("my_cards") or []
            print(
                f"TABLE: cards={mc} board={state.get('board')} "
                f"pot={float(state.get('pot') or 0):.0f} "
                f"call={float(state.get('to_call') or 0):.0f} "
                f"bal={float(state.get('balance') or 0):.0f}",
                flush=True,
            )
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            print(f"ERROR: {exc}", file=sys.stderr, flush=True)
            publish_status({"status": f"Scrape error: {exc}", "warnings": [str(exc)]})
        elapsed = time.perf_counter() - t0
        time.sleep(max(0.0, interval - elapsed))

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
        raise SystemExit(0)
