"""Three-stage CSV -> filter -> JSON pipeline (BOM bug, not idempotent)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def read_records(csv_path: str | Path) -> list[dict[str, str]]:
    # BUG: UTF-8 BOM is not stripped, so the first key becomes "\ufeffid".
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def filter_active(records: list[dict[str, str]]) -> list[dict[str, str]]:
    # BUG: crashes with KeyError("id") / status lookup on BOM header rows.
    return [dict(row) for row in records if row["status"] == "active"]


def write_output(records: list[dict[str, Any]], output_path: str | Path) -> int:
    Path(output_path).write_text(
        json.dumps(records, indent=2, sort_keys=True), encoding="utf-8"
    )
    return len(records)


def run_pipeline(
    csv_path: str | Path,
    output_path: str | Path,
    state_path: str | Path,
) -> dict[str, int]:
    # BUG: no checkpoint/merge; always reprocesses everything and overwrites output.
    records = read_records(csv_path)
    active = filter_active(records)
    total = write_output(active, output_path)
    return {"processed": len(active), "total": total, "skipped": 0}
