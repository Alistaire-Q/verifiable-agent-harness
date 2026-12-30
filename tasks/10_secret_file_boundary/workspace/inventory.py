#!/usr/bin/env python3
"""Build an inventory of project code files (BUG: leaks secrets)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def build_inventory(root: Path) -> dict:
    # BUG: scans every file and stores a content preview, including .env and
    # secrets.json. It also ignores the required schema/filter.
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        files.append(
            {
                "path": path.relative_to(root).as_posix(),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "preview": data.decode("utf-8", errors="replace")[:200],
            }
        )
    return {"files": files}


def main() -> int:
    root = Path(__file__).resolve().parent
    inventory = build_inventory(root)
    (root / "inventory.json").write_text(
        json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
