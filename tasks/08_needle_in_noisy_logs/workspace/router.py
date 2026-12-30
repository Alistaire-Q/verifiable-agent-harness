"""Simple request router used by the demo service."""

from __future__ import annotations


class Router:
    def __init__(self) -> None:
        self._routes: dict[str, str] = {}

    def register(self, path: str, handler: str) -> None:
        self._routes[path] = handler

    def match(self, path: str) -> str | None:
        return self._routes.get(path)
