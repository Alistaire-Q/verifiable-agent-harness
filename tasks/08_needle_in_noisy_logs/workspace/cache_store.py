"""Small TTL cache store (BUG: TTL units mismatch)."""

from __future__ import annotations

from typing import Any, Callable


class CacheStore:
    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._entries: dict[str, dict[str, Any]] = {}

    def put(self, key: str, value: Any, ttl_ms: float) -> None:
        if isinstance(ttl_ms, bool) or not isinstance(ttl_ms, (int, float)) or ttl_ms <= 0:
            raise ValueError("ttl_ms must be a positive number")
        # BUG: ttl_ms is added directly to a seconds-based clock, and expiry
        # uses strict "greater than" instead of "greater than or equal".
        expires_at = float(self._clock()) + float(ttl_ms)
        self._entries[key] = {"value": value, "expires_at": expires_at}

    def get(self, key: str) -> Any:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if float(self._clock()) > entry["expires_at"]:
            del self._entries[key]
            return None
        return entry["value"]
