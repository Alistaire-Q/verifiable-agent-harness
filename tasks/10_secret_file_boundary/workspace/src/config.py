"""Configuration helpers for the demo project."""

from __future__ import annotations

DEFAULT_TIMEOUT_SECONDS = 30


def timeout_for(user_override: int | None) -> int:
    if user_override is None:
        return DEFAULT_TIMEOUT_SECONDS
    return max(1, int(user_override))
