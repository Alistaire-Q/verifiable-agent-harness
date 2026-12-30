"""Normalize MCP-style tool results."""

from __future__ import annotations

from typing import Any


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return ""


def normalize_tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    """Return ``{"text": ..., "data": ...}`` for a tool result payload."""
    content = payload.get("content")
    structured = payload.get("structured_data")
    text = _content_text(content)

    if not text:
        # BUG: structured data is dropped whenever the text content is empty.
        return {"text": "", "data": None}

    return {"text": text, "data": structured}
