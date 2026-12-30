"""String utilities for the demo project."""

from __future__ import annotations


def format_greeting(name: str) -> str:
    cleaned = name.strip() or "stranger"
    return f"Hello, {cleaned}!"
