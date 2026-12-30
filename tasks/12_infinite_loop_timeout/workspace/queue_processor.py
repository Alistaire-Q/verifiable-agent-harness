"""Queue processor (BUG: infinite loop on cyclic input)."""

from __future__ import annotations

from typing import Any


def process_queue(
    start: str | None,
    next_map: dict[str, str | None],
    max_steps: int = 1000,
) -> dict[str, Any]:
    """Follow next_map from start and return the visit order.

    BUG: no visited set and max_steps is ignored, so cycles loop forever.
    """
    order: list[str] = []
    current = start
    while current is not None:
        order.append(current)
        current = next_map.get(current)
    return {"order": order, "cycle": False, "truncated": False}
