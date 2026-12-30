"""Load YAML/JSON configuration files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from config import apply_defaults


def read_config(source: dict[str, Any] | str | Path) -> dict[str, Any]:
    """Return the raw mapping from a mapping or a YAML/JSON file."""
    if isinstance(source, dict):
        return dict(source)
    path = Path(source)
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a mapping")
    return data


def load_config(source: dict[str, Any] | str | Path) -> dict[str, Any]:
    """Load a configuration (currently flat v1 only)."""
    return apply_defaults(read_config(source))
