"""Configuration entry updaters (currently not idempotent)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def add_ini_entry(path: str | Path, section: str, key: str, value: Any) -> bool:
    # BUG: blindly appends a line, duplicating entries and ignoring sections.
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        if handle.tell() == 0:
            handle.write(f"[{section}]\n")
        handle.write(f"{key} = {value}\n")
    return True


def add_toml_entry(path: str | Path, section: str, key: str, value: Any) -> bool:
    # BUG: blindly appends, duplicating keys and sections.
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(f"\n[{section}]\n{key} = {json.dumps(value)}\n")
    return True


def add_json_entry(path: str | Path, key: str, value: Any) -> bool:
    # BUG: overwrites the whole object and drops all existing entries.
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps({key: value}, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return True
