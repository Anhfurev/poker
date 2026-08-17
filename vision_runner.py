"""Minimal vision runner: load HTML (file or URL via Playwright) and publish table state to dashboard.

Usage:
  python vision_runner.py --html PATH_OR_URL

This keeps only the vision parsing and dashboard publishing; other engines/settings removed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from minimal_vision import parse_table_state_from_html
from dashboard import start_dashboard_server, publish_status
import json


def load_config(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_html_from_path_or_url(p: str) -> tuple[str, str, str]:
    """Return (html, url, title). If p looks like a file path, read it; otherwise fetch via Playwright."""
    path = Path(p)
    if path.is_file():
        html = path.read_text(encoding="utf-8")
        return html, f"file://{path}", path.name

    # fetch remote URL with Playwright headless
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(p, wait_until="domcontentloaded", timeout=20000)
        title = page.title() or p
        html = page.content()
        browser.close()
    return html, p, title


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", required=True, help="Path to local HTML file or URL to fetch")
    ap.add_argument("--config", default="config.json", help="Path to config.json")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    port = int(cfg.get("dashboard_port", 8765))
    start_dashboard_server(port)

    html, url, title = read_html_from_path_or_url(args.html)
    try:
        result = parse_table_state_from_html(html=html, url=url, title=title, config=cfg)
    except Exception as e:
        publish_status({"status": f"Vision parse error: {e}", "warnings": []})
        return 1

    payload = {
        "table_url": url,
        "status": result.get("status", ""),
        "my_cards": result.get("my_cards", []),
        "board": result.get("board", []),
        "pot": result.get("pot", 0.0),
        "to_call": result.get("to_call", 0.0),
        "balance": result.get("balance", 0.0),
        "warnings": result.get("warnings", []),
        "notes": result.get("field_notes", {}),
        "pilot": result.get("pilot", {}),
        "raw": result,
    }
    publish_status(payload)
    print(f"Published status to dashboard at http://127.0.0.1:{port}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
