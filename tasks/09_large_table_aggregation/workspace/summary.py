"""Transaction aggregation (currently truncated and incomplete)."""

from __future__ import annotations

import csv
from pathlib import Path


def summarize(csv_path: str | Path) -> dict:
    """Summarize completed totals and anomalous transactions.

    BUG: only reads the first 100 rows and never detects anomalies.
    """
    count = 0
    totals: dict[str, int] = {}
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader):
            if index >= 100:
                break
            if row["status"] == "completed":
                count += 1
                category = row["category"]
                totals[category] = totals.get(category, 0) + int(row["amount"])
    return {"count": count, "total_by_category": totals, "anomalies": []}
