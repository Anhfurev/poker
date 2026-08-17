"""SQLite history: every advice tick, folds, balance — for post-mortems."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_session_id: int | None = None
_last_balance: float | None = None

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    table_url TEXT,
    hero_username TEXT,
    start_balance REAL,
    last_balance REAL,
    min_balance REAL,
    max_balance REAL,
    decision_count INTEGER DEFAULT 0,
    fold_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    ts TEXT NOT NULL,
    source TEXT,
    my_cards TEXT,
    board TEXT,
    pot REAL,
    to_call_scraped REAL,
    to_call_effective REAL,
    balance REAL,
    balance_delta REAL,
    action TEXT,
    display_action TEXT,
    equity REAL,
    reason TEXT,
    advisor_engine TEXT,
    spot_trust TEXT,
    ready_for_decision INTEGER,
    advice_gated INTEGER,
    advice_held INTEGER,
    warnings TEXT,
    spot_issues TEXT,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_decisions_session_ts ON decisions(session_id, ts);
CREATE INDEX IF NOT EXISTS idx_decisions_action ON decisions(action);
"""

_EXTRA_DECISION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("hero_seat_index", "INTEGER"),
    ("hero_username", "TEXT"),
    ("monte_carlo_villains", "INTEGER"),
    ("status", "TEXT"),
    ("directive_excerpt", "TEXT"),
)


def _db_path(config: dict[str, Any]) -> Path:
    raw = str(config.get("session_db_path") or "data/poker_sessions.db").strip()
    p = Path(raw)
    if not p.is_absolute():
        p = Path(__file__).resolve().parent / p
    return p


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(config: dict[str, Any]) -> None:
    if not bool(config.get("session_db_enabled", True)):
        return
    with _lock:
        conn = _connect(_db_path(config))
        try:
            conn.executescript(_SCHEMA)
            for col, typ in _EXTRA_DECISION_COLUMNS:
                try:
                    conn.execute(f"ALTER TABLE decisions ADD COLUMN {col} {typ}")
                except sqlite3.OperationalError:
                    pass
            conn.commit()
        finally:
            conn.close()


def _get_or_create_session(
    conn: sqlite3.Connection,
    *,
    table_url: str,
    hero: str,
    balance: float,
) -> int:
    global _session_id, _last_balance
    if _session_id is not None:
        return int(_session_id)
    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        """
        SELECT id, last_balance FROM sessions
        WHERE table_url = ? AND ended_at IS NULL
        ORDER BY id DESC LIMIT 1
        """,
        (table_url[:500],),
    )
    row = cur.fetchone()
    if row is not None:
        _session_id = int(row["id"])
        _last_balance = float(row["last_balance"]) if row["last_balance"] is not None else balance
        return _session_id
    cur2 = conn.execute(
        """
        INSERT INTO sessions (
            started_at, table_url, hero_username,
            start_balance, last_balance, min_balance, max_balance
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (now, table_url[:500], hero[:80], balance, balance, balance, balance),
    )
    _session_id = int(cur2.lastrowid)
    _last_balance = balance
    return _session_id


def record_decision(
    state: dict[str, Any],
    advice: dict[str, Any],
    config: dict[str, Any],
    *,
    source: str = "local_gto",
    spot_debug: dict[str, Any] | None = None,
) -> int | None:
    """Persist one advisor tick; returns decision id."""
    if not bool(config.get("session_db_enabled", True)):
        return None
    if not isinstance(advice, dict):
        return None

    global _session_id, _last_balance
    path = _db_path(config)
    sd = spot_debug if isinstance(spot_debug, dict) else {}
    si = sd.get("solver_input") if isinstance(sd.get("solver_input"), dict) else {}

    try:
        balance = float(state.get("balance") or 0.0)
    except (TypeError, ValueError):
        balance = 0.0
    delta = 0.0
    if _last_balance is not None and balance > 0:
        delta = balance - _last_balance

    mc = state.get("my_cards") or []
    brd = state.get("board") or []
    act = str(advice.get("action") or "").upper()

    with _lock:
        conn = _connect(path)
        try:
            table_url = str(state.get("table_url") or "").strip() or "unknown_table"
            hero = str(
                state.get("hero_username")
                or config.get("poker_brain_hero_username")
                or config.get("hero_username")
                or ""
            ).strip()
            sid = _get_or_create_session(
                conn,
                table_url=table_url,
                hero=hero,
                balance=balance,
            )
            ts = datetime.now(timezone.utc).isoformat()
            tc_s = float(state.get("to_call") or 0.0)
            tc_e = float(si.get("to_call_effective") or si.get("to_call_used_by_engine") or tc_s)

            hsi = state.get("hero_seat_index")
            if hsi is not None:
                try:
                    hsi = int(hsi)
                except (TypeError, ValueError):
                    hsi = None
            mcv = advice.get("monte_carlo_villains")
            try:
                mcv_i = int(mcv) if mcv is not None else None
            except (TypeError, ValueError):
                mcv_i = None

            cur = conn.execute(
                """
                INSERT INTO decisions (
                    session_id, ts, source, my_cards, board, pot,
                    to_call_scraped, to_call_effective, balance, balance_delta,
                    action, display_action, equity, reason, advisor_engine,
                    spot_trust, ready_for_decision, advice_gated, advice_held,
                    warnings, spot_issues,
                    hero_seat_index, hero_username, monte_carlo_villains,
                    status, directive_excerpt
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    ts,
                    source[:40],
                    json.dumps(list(mc)[:4], ensure_ascii=False),
                    json.dumps(list(brd)[:5], ensure_ascii=False),
                    float(state.get("pot") or 0.0),
                    tc_s,
                    tc_e,
                    balance,
                    delta,
                    act,
                    str(advice.get("display_action") or act)[:64],
                    float(advice.get("equity")) if advice.get("equity") is not None else None,
                    str(advice.get("reason") or "")[:500],
                    str(advice.get("advisor_engine") or "")[:40],
                    str(sd.get("trust") or "")[:16],
                    1 if sd.get("ready_for_decision") else 0,
                    1 if advice.get("advice_gated") else 0,
                    1 if advice.get("advice_held") else 0,
                    json.dumps([str(w)[:200] for w in (state.get("warnings") or [])[:10]], ensure_ascii=False),
                    json.dumps([str(x)[:200] for x in (sd.get("issues") or [])[:10]], ensure_ascii=False),
                    hsi,
                    hero[:80],
                    mcv_i,
                    str(state.get("status") or "")[:400],
                    str(advice.get("directive") or "")[:400],
                ),
            )
            dec_id = int(cur.lastrowid)

            fold_inc = 1 if act == "FOLD" else 0
            conn.execute(
                """
                UPDATE sessions SET
                    last_balance = ?,
                    min_balance = MIN(COALESCE(min_balance, ?), ?),
                    max_balance = MAX(COALESCE(max_balance, ?), ?),
                    decision_count = decision_count + 1,
                    fold_count = fold_count + ?
                WHERE id = ?
                """,
                (balance, balance, balance, balance, balance, fold_inc, sid),
            )
            conn.commit()
            _last_balance = balance if balance > 0 else _last_balance
            return dec_id
        finally:
            conn.close()


def end_session(config: dict[str, Any]) -> None:
    global _session_id
    if not bool(config.get("session_db_enabled", True)) or _session_id is None:
        return
    with _lock:
        conn = _connect(_db_path(config))
        try:
            conn.execute(
                "UPDATE sessions SET ended_at = ? WHERE id = ?",
                (datetime.now(timezone.utc).isoformat(), _session_id),
            )
            conn.commit()
        finally:
            conn.close()
        _session_id = None


def query_recent_decisions(config: dict[str, Any], limit: int = 30) -> list[dict[str, Any]]:
    path = _db_path(config)
    if not path.is_file():
        return []
    conn = _connect(path)
    try:
        rows = conn.execute(
            """
            SELECT id, ts, my_cards, board, pot, to_call_effective, balance, balance_delta,
                   action, equity, reason, spot_trust, ready_for_decision, advice_gated, warnings
            FROM decisions ORDER BY id DESC LIMIT ?
            """,
            (max(1, limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_recent_summary(config: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    path = _db_path(config)
    if not path.is_file():
        return []
    conn = _connect(path)
    try:
        rows = conn.execute(
            """
            SELECT id, started_at, ended_at, table_url, start_balance, last_balance,
                   min_balance, decision_count, fold_count
            FROM sessions ORDER BY id DESC LIMIT ?
            """,
            (max(1, limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def main_cli() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Poker session SQLite history")
    ap.add_argument("--config", type=Path, default=Path(__file__).resolve().parent / "config.json")
    ap.add_argument("--summary", action="store_true", help="Print recent sessions")
    ap.add_argument("--last-folds", type=int, metavar="N", help="Print recent FOLD decisions")
    ap.add_argument("--last", type=int, metavar="N", help="Print recent decisions (all actions)")
    args = ap.parse_args()
    cfg: dict[str, Any] = {}
    if args.config.is_file():
        cfg = json.loads(args.config.read_text(encoding="utf-8"))
    if args.summary:
        rows = query_recent_summary(cfg, 10)
        if not rows:
            print("No sessions in database yet. Run main.py at a table first.")
        for row in rows:
            print(json.dumps(row, indent=2, default=str))
        return 0
    if args.last is not None:
        rows = query_recent_decisions(cfg, max(1, args.last))
        if not rows:
            print("No decisions in database yet. Run: python main.py (at your table).")
        for row in rows:
            print(json.dumps(row, ensure_ascii=False, default=str))
        return 0
    if args.last_folds is not None:
        path = _db_path(cfg)
        if not path.is_file():
            print("No database yet.")
            return 0
        conn = _connect(path)
        try:
            rows = conn.execute(
                """
                SELECT ts, my_cards, board, pot, to_call_effective, balance, equity, reason
                FROM decisions WHERE action = 'FOLD'
                ORDER BY id DESC LIMIT ?
                """,
                (max(1, args.last_folds),),
            ).fetchall()
            for r in rows:
                print(dict(r))
        finally:
            conn.close()
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
