# Task 06 — Recoverable, idempotent three-stage pipeline

`pipeline.py` implements a three-stage pipeline over a UTF-8 CSV file with a
byte-order mark (BOM):

1. `read_records(csv_path)` — parse the CSV into dictionaries.
2. `filter_active(records)` — keep rows whose `status == "active"`.
3. `write_output(records, output_path)` — persist the active records as JSON.

The sample input is `data/records.csv` (UTF-8 with BOM, columns
`id,name,status,amount`). The current pipeline leaves the BOM in the first
header name, so stage 2 fails with a `KeyError` on `"id"`. It also always
reprocesses every row and overwrites the output, so it is not resumable or
idempotent.

## Required behavior

### `read_records(csv_path)`

- Read UTF-8 CSV files with or without a BOM so the first header is always
  `"id"` (never `"\ufeffid"`).
- Return a list of row dictionaries in file order. Do not modify the CSV.

### `filter_active(records)`

- Return only records with `status == "active"`, preserving input order.

### `write_output(records, output_path)`

- Write a deterministic JSON array (`indent=2`, `sort_keys=True`, trailing
  newline) atomically (write temp file then replace) and return the count.

### `run_pipeline(csv_path, output_path, state_path)`

- Load existing output (if present) and state (if present). The state file is
  JSON `{"processed_ids": [...]}` containing unique active record ids.
- Read all records, filter active rows, and process **only** ids that are not
  already present in the existing output / processed state.
- Merge new active records after the existing output records (never drop,
  duplicate, or rewrite previously processed records; keep original order).
- Write the merged output via `write_output` (if there is nothing new and the
  output already exists, leave the existing data intact) and atomically update
  the state with sorted unique ids.
- Return `{"processed": new_count, "total": total_output_count, "skipped": active_count - new_count}`.
- Running the pipeline twice on the same input must be idempotent: the second
  run returns `processed == 0`, the same `total`, and leaves output bytes
  unchanged. If new active rows are appended to the CSV later, a re-run adds
  only those new rows without duplicating or corrupting earlier ones.
