"""Hand identity for table-image memory (HUD removed)."""

from __future__ import annotations

from typing import Any


def _hand_id(state: dict[str, Any]) -> tuple[str, ...] | None:
    mc = state.get("my_cards") or []
    if not isinstance(mc, list) or len(mc) != 2:
        return None
    return (str(mc[0]).strip(), str(mc[1]).strip())


def augment_config_for_hand(
    state: dict[str, Any],
    config: dict[str, Any],
    prev: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a shallow copy of config (no per-hand HUD injection)."""
    return dict(config)
