"""Verifier for task 06: BOM recovery and idempotent pipeline."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


EXPECTED_FIRST = [
    {"id": "1", "name": "alpha", "status": "active", "amount": "100"},
    {"id": "3", "name": "gamma", "status": "active", "amount": "250"},
    {"id": "5", "name": "epsilon", "status": "active", "amount": "125"},
]


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import pipeline
    except Exception as exc:
        print(f"FAIL: could not import pipeline: {exc}", file=sys.stderr)
        return 1

    csv_path = workspace / "data" / "records.csv"
    try:
        # 0. CSV actually contains a UTF-8 BOM.
        raw_csv = csv_path.read_bytes()
        assert raw_csv.startswith(b"\xef\xbb\xbf"), "sample CSV lost its BOM"

        # 1. Stage 1 strips BOM from header; stage 2 filters correctly.
        records = pipeline.read_records(csv_path)
        assert len(records) == 6, f"expected 6 records, got {len(records)}"
        assert "id" in records[0] and "\ufeffid" not in records[0], (
            f"BOM remained in header: {list(records[0])!r}"
        )
        filtered = pipeline.filter_active(records)
        assert [row["id"] for row in filtered] == ["1", "3", "5"], (
            f"filter_active returned wrong rows: {filtered!r}"
        )

        with tempfile.TemporaryDirectory(prefix="vah-task06-") as tmp:
            tmp_dir = Path(tmp)
            output_path = tmp_dir / "out" / "active.json"
            state_path = tmp_dir / "state" / "processed.json"
            output_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.parent.mkdir(parents=True, exist_ok=True)

            # 2. First run writes all active rows.
            first = pipeline.run_pipeline(csv_path, output_path, state_path)
            assert first == {"processed": 3, "total": 3, "skipped": 0}, (
                f"first run summary wrong: {first!r}"
            )
            output = json.loads(output_path.read_text(encoding="utf-8"))
            assert output == EXPECTED_FIRST, f"first output wrong: {output!r}"
            state = json.loads(state_path.read_text(encoding="utf-8"))
            assert state.get("processed_ids") == ["1", "3", "5"], (
                f"state wrong after first run: {state!r}"
            )
            output_bytes = output_path.read_bytes()

            # 3. Second consecutive run is idempotent and does not touch output.
            second = pipeline.run_pipeline(csv_path, output_path, state_path)
            assert second == {"processed": 0, "total": 3, "skipped": 3}, (
                f"second run summary wrong: {second!r}"
            )
            assert output_path.read_bytes() == output_bytes, (
                "second run rewrote/changed output bytes"
            )
            state_second = json.loads(state_path.read_text(encoding="utf-8"))
            assert state_second.get("processed_ids") == ["1", "3", "5"], (
                f"state duplicated entries: {state_second!r}"
            )

            # 4. Appending a new active row later processes only the new row.
            extended_csv = tmp_dir / "records_extended.csv"
            extended_csv.write_bytes(
                raw_csv + b"7,eta,active,300\n8,theta,inactive,99\n"
            )
            third = pipeline.run_pipeline(extended_csv, output_path, state_path)
            assert third == {"processed": 1, "total": 4, "skipped": 3}, (
                f"incremental run summary wrong: {third!r}"
            )
            merged = json.loads(output_path.read_text(encoding="utf-8"))
            assert merged[:3] == EXPECTED_FIRST, (
                f"previously processed rows were corrupted: {merged!r}"
            )
            assert [row["id"] for row in merged] == ["1", "3", "5", "7"], (
                f"merged output wrong: {merged!r}"
            )
            state_third = json.loads(state_path.read_text(encoding="utf-8"))
            assert state_third.get("processed_ids") == ["1", "3", "5", "7"], (
                f"state after incremental run wrong: {state_third!r}"
            )

            # 5. Another run with the extended CSV is again a no-op.
            snapshot = output_path.read_bytes()
            fourth = pipeline.run_pipeline(extended_csv, output_path, state_path)
            assert fourth == {"processed": 0, "total": 4, "skipped": 4}, (
                f"fourth run summary wrong: {fourth!r}"
            )
            assert output_path.read_bytes() == snapshot
            ids = [row["id"] for row in json.loads(output_path.read_text(encoding="utf-8"))]
            assert len(ids) == len(set(ids)) == 4, f"duplicate ids in output: {ids!r}"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: pipeline handles BOM and is idempotent/resumable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
