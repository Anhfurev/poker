"""Equity realization factor R: scales raw Monte Carlo equity by hand playability."""

from __future__ import annotations

from typing import Any

_RANKS = "23456789TJQKA"


def _rank_idx(ch: str) -> int:
    ch = ch.upper()
    if ch not in _RANKS:
        return 0
    return _RANKS.index(ch)


def equity_realization_factor(hero_labels: list[str], config: dict[str, Any]) -> tuple[float, str]:
    """Return (R multiplier, category label) for ``my_cards`` string labels like ``Ah``, ``5d``."""
    if not isinstance(hero_labels, list) or len(hero_labels) != 2:
        return 1.0, "unknown"
    a = str(hero_labels[0]).strip()
    b = str(hero_labels[1]).strip()
    if len(a) != 2 or len(b) != 2:
        return 1.0, "unknown"
    r1, s1 = a[0], a[1].lower()
    r2, s2 = b[0], b[1].lower()
    if r1 == r2:
        return float(config.get("equity_realization_pocket_pair", 1.15)), "pocket_pair"
    suited = s1 == s2
    hi = max(_rank_idx(r1), _rank_idx(r2))
    lo = min(_rank_idx(r1), _rank_idx(r2))
    gap = hi - lo
    if suited:
        if gap <= 3:
            return float(config.get("equity_realization_suited_connector", 1.2)), "suited_connector"
        if hi >= _RANKS.index("J"):
            return float(config.get("equity_realization_suited_broadway", 1.05)), "suited_broadway"
        return float(config.get("equity_realization_suited_other", 1.1)), "suited_other"
    # offsuit
    if hi >= _RANKS.index("J") and lo >= _rank_idx("T"):
        return float(config.get("equity_realization_offsuit_broadway", 0.85)), "offsuit_broadway"
    return float(config.get("equity_realization_offsuit_weak", 0.8)), "offsuit_weak"
