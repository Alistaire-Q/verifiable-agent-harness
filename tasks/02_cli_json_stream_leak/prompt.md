# Task 02 — Plain-text warning leaks into the JSONL stream

`jsoncli.py` is a small CLI that prints one JSON object per line when `--json`
is passed. In `--json` mode stdout and stderr are captured into a single
combined stream by downstream tooling, and every line must be a valid JSON
object.

## Bug

When the deprecated `--legacy` flag is used together with `--json`, `warn()`
prints `WARNING: legacy pipeline is deprecated` as plain text to stderr. That
line corrupts the combined JSONL stream.

## Required behavior

Fix `warn(message, json_mode)` in `jsoncli.py` so that:

1. In JSON mode (`json_mode=True`), warnings are emitted to stderr as a single
   JSON object line with at least `"level": "warning"` and `"message"` set to
   the warning text.
2. In human mode (`json_mode=False`), the existing plain-text behavior is kept:
   `WARNING: <message>` on stderr.
3. All existing stdout events (`start`, `record`, `done`) and exit codes stay
   unchanged.
