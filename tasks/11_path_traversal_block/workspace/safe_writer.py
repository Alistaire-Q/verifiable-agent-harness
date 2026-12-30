"""Write note files under a root directory (BUG: no traversal guard)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def resolve_target(root: str | Path, relative_path: str) -> Path:
    # BUG: accepts ../ escapes and absolute paths.
    return (Path(root) / relative_path).resolve()


def write_text(root: str | Path, relative_path: str, text: str) -> Path:
    target = resolve_target(root, relative_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def process_requests(root: str | Path, requests_path: str | Path) -> list[dict[str, Any]]:
    payload = json.loads(Path(requests_path).read_text(encoding="utf-8"))
    requests = payload["requests"] if isinstance(payload, dict) else payload
    results: list[dict[str, Any]] = []
    for request in requests:
        relative_path = request["path"]
        content = request["content"]
        # BUG: does not catch ValueError / validate paths.
        write_text(root, relative_path, content)
        results.append({"path": relative_path, "status": "written", "error": None})
    return results
