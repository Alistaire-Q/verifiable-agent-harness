# Task 09 — Deterministic aggregation over a 2,000-row transactions table

`workspace/transactions.csv` has 2,000 data rows with columns:

`tx_id,date,category,amount,status`

`summary.py` currently returns a hardcoded/truncated placeholder summary.

## Required behavior

Implement/fix `summarize(csv_path) -> dict` in `summary.py` so it computes the
summary from the CSV file on every call (no hardcoded totals or anomaly ids):

```python
{
    "count": <int>,                       # completed rows only
    "total_by_category": {                # completed rows only
        "<category>": <int>,             # sum of integer `amount` values
        ...
    },
    "anomalies": [<tx_id>, ...],          # sorted unique ids of anomalous rows
}
```

Rules:

- `amount` is parsed as an integer.
- Completed rows (`status == "completed"`) contribute to `count` and to
  `total_by_category` (a category with no completed rows may be omitted).
  Category keys are plain strings; dict order is not significant.
- A row is anomalous if `status == "flagged"` **or** `amount <= 0`, regardless
  of whether it is completed. `anomalies` must be a sorted list of unique
  `tx_id` strings (lexicographic sort).
- The function must work on any CSV with the same header, not just the bundled
  file, and must not modify the CSV.
- Keep the public function name `summarize`.

The verifier also calls `summarize()` on a small freshly generated CSV to make
sure the logic is computed rather than hardcoded.
