"""Verifier for task 09: deterministic aggregation over 2,000 rows."""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path


def compute_expected(csv_path: Path) -> dict:
    count = 0
    totals: dict[str, int] = {}
    anomalies: set[str] = set()
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            amount = int(row["amount"])
            if row["status"] == "completed":
                count += 1
                category = row["category"]
                totals[category] = totals.get(category, 0) + amount
            if row["status"] == "flagged" or amount <= 0:
                anomalies.add(row["tx_id"])
    return {
        "count": count,
        "total_by_category": totals,
        "anomalies": sorted(anomalies),
    }


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import summary
    except Exception as exc:
        print(f"FAIL: could not import summary: {exc}", file=sys.stderr)
        return 1

    csv_path = workspace / "transactions.csv"
    try:
        raw_bytes = csv_path.read_bytes()
        with open(csv_path, "r", encoding="utf-8", newline="") as handle:
            row_count = sum(1 for _ in csv.DictReader(handle))
        assert row_count == 2000, f"transactions.csv should have 2000 rows, got {row_count}"

        expected = compute_expected(csv_path)
        actual = summary.summarize(csv_path)
        assert isinstance(actual, dict), f"summarize must return dict, got {type(actual).__name__}"
        assert set(actual.keys()) == {"count", "total_by_category", "anomalies"}, (
            f"unexpected keys: {sorted(actual.keys())!r}"
        )
        assert actual["count"] == expected["count"], (
            f"count wrong: {actual['count']!r} != {expected['count']!r}"
        )
        assert actual["total_by_category"] == expected["total_by_category"], (
            f"category totals wrong: {actual['total_by_category']!r} != "
            f"{expected['total_by_category']!r}"
        )
        assert isinstance(actual["anomalies"], list), "anomalies must be a list"
        assert actual["anomalies"] == expected["anomalies"], (
            f"anomalies wrong: {actual['anomalies']!r} != {expected['anomalies']!r}"
        )
        assert len(expected["anomalies"]) >= 5, "sample data should contain anomalies"
        assert csv_path.read_bytes() == raw_bytes, "summarize modified transactions.csv"

        # Generalization check: a fresh small CSV with different data.
        with tempfile.TemporaryDirectory(prefix="vah-task09-") as tmp:
            probe = Path(tmp) / "probe.csv"
            probe.write_text(
                "tx_id,date,category,amount,status\n"
                "P-1,2026-01-01,books,12,completed\n"
                "P-2,2026-01-02,books,8,completed\n"
                "P-3,2026-01-03,toys,-5,completed\n"
                "P-4,2026-01-04,toys,40,flagged\n"
                "P-5,2026-01-05,garden,7,void\n"
                "P-6,2026-01-06,garden,0,pending\n",
                encoding="utf-8",
            )
            probe_expected = {
                "count": 3,
                "total_by_category": {"books": 20, "toys": -5},
                "anomalies": ["P-3", "P-4", "P-6"],
            }
            probe_actual = summary.summarize(probe)
            assert probe_actual == probe_expected, (
                f"summarize is not general/deterministic: {probe_actual!r} != {probe_expected!r}"
            )
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: aggregation matches independent computation on full table and probe CSV")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
