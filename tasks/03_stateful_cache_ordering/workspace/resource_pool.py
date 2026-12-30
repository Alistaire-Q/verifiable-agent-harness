"""A tiny in-memory resource pool with caching."""

from __future__ import annotations

from typing import Any, Iterable


class ResourcePool:
    def __init__(self, resources: Iterable[dict[str, Any]] | None = None) -> None:
        self._resources: list[dict[str, Any]] = []
        self._cache: list[dict[str, Any]] | None = None
        if resources:
            for resource in resources:
                self.add(resource)

    @staticmethod
    def _sort_key(resource: dict[str, Any]) -> tuple[str, str]:
        return (str(resource.get("kind", "")), str(resource.get("name", "")))

    def add(self, resource: dict[str, Any]) -> None:
        if not isinstance(resource, dict):
            raise TypeError("resource must be a dict")
        self._resources.append(dict(resource))
        self._cache = None

    def _load(self) -> list[dict[str, Any]]:
        if self._cache is None:
            self._cache = [dict(resource) for resource in self._resources]
        return self._cache

    def list_resources(self) -> list[dict[str, Any]]:
        cached = self._load()
        if self._cache is not None and len(cached) == len(self._resources):
            # BUG: cold cache returns the raw, unsorted list; warm cache sorts.
            if getattr(self, "_warmed", False):
                return [dict(resource) for resource in sorted(cached, key=self._sort_key)]
            self._warmed = True
            return list(cached)
        return [dict(resource) for resource in sorted(cached, key=self._sort_key)]
