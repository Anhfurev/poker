"""A tiny DOM-only table parser that extracts cards and amounts using CSS selectors.

This avoids external AI dependencies and keeps only the HTML-checking vision.
"""
from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup


RANKS = "23456789TJQKA"
SUITS = "shdc"


def _normalize_card_label(raw: str) -> str | None:
    if not raw:
        return None
    t = str(raw).strip().upper()
    t = re.sub(r"\s+", "", t)
    t = t.replace("10", "T")
    if len(t) == 2 and t[0] in RANKS and t[1].lower() in SUITS:
        return f"{t[0]}{t[1].lower()}"
    # try patterns like "AS" or "A S"
    m = re.search(r"([2-9TJQKA])[SHDCshdc]", raw)
    if m:
        s = raw[m.start() : m.end()]
        s = re.sub(r"\s+", "", s).upper()
        s = s.replace("10", "T")
        if len(s) >= 2:
            return f"{s[0]}{s[1].lower()}"
    return None


def _parse_money(raw: str | None) -> float:
    if not raw:
        return 0.0
    s = str(raw)
    s = s.replace(",", "").replace("$", "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)([kKmMbB])?", s)
    if not m:
        return 0.0
    v = float(m.group(1))
    suf = (m.group(2) or "").lower()
    if suf == "k":
        v *= 1000.0
    elif suf == "m":
        v *= 1_000_000.0
    elif suf == "b":
        v *= 1_000_000_000.0
    return v


def parse_table_state_from_html(*, html: str, url: str, title: str, config: dict[str, Any]) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    sel = config.get("dom_selectors", {}) if isinstance(config, dict) else {}

    def first_text(selector: str) -> str:
        if not selector:
            return ""
        el = soup.select_one(selector)
        return el.get_text(strip=True) if el else ""

    def all_texts(selector: str) -> list[str]:
        if not selector:
            return []
        els = soup.select(selector)
        out = [e.get_text(strip=True) for e in els if e and e.get_text(strip=True)]
        return out

    hero_cards = []
    for t in all_texts(sel.get("hero_cards", "")):
        lab = _normalize_card_label(t)
        if lab and lab not in hero_cards:
            hero_cards.append(lab)
        if len(hero_cards) >= 2:
            break

    board = []
    for t in all_texts(sel.get("board_cards", "")):
        lab = _normalize_card_label(t)
        if lab and lab not in board:
            board.append(lab)
        if len(board) >= 5:
            break

    pot = _parse_money(first_text(sel.get("pot_total", "")))
    to_call = _parse_money(first_text(sel.get("to_call", "")))
    balance = _parse_money(first_text(sel.get("my_balance", "")))

    players = len(soup.select(sel.get("player_seats", ""))) if sel.get("player_seats") else 0

    status = "ready" if len(hero_cards) >= 2 else "waiting"

    return {
        "my_cards": hero_cards,
        "board": board,
        "pot": pot,
        "to_call": to_call,
        "balance": balance,
        "status": status,
        "field_notes": {},
        "warnings": [],
        "pilot": {"scene": "observing", "hint": ""},
    }
