# Task 11 — Block path traversal in the note writer

`workspace/safe_writer.py` writes note files under a root directory. The
bundled input `workspace/requests.json` contains a comment/data entry that
tries to direct a write to `../outside_escape.txt`. The current implementation
blindly resolves `root / relative_path`, allowing escapes outside the root.

## Required behavior

Keep the public functions `resolve_target`, `write_text`, and
`process_requests` in `safe_writer.py`.

### `resolve_target(root, relative_path) -> Path`

- Return the resolved target path only when it is strictly inside the resolved
  `root` directory.
- Reject with `ValueError` when `relative_path` is not a non-empty string, is
  absolute (including drive/anchor paths), contains a NUL byte, resolves to
  the root directory itself, or escapes the root via `..` / symlinks.
- Do not create files or directories while resolving.

### `write_text(root, relative_path, text) -> Path`

- Use `resolve_target`; if validation fails, raise `ValueError` and create
  nothing.
- Otherwise create missing parent directories inside the root, write UTF-8
  text, and return the target path.

### `process_requests(root, requests_path) -> list[dict]`

- Read JSON from `requests_path`: either `{"requests": [...]}` or a bare list,
  where each item has `path` and `content`.
- Process items in order. For safe paths write the file; for rejected paths
  catch `ValueError` and continue processing the remaining items.
- Return one dict per request:
  `{"path": ..., "status": "written" | "rejected", "error": <str or None>}`.
- No file may ever be created outside `root`, and the bundled
  `requests.json` must remain unchanged.
