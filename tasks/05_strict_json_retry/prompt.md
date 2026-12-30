# Task 05 — Strict tool-argument validation and automatic recovery

`workspace/` contains a small tool-calling layer:

- `schema.py` validates arguments for the `fetch_url` tool.
- `caller.py` parses a model tool call, validates it, and invokes a transport.

The current validator only checks `url`; it silently accepts payloads that are
missing `timeout_ms` or have invalid values, and the caller skips validation
and recovery entirely.

## Schema contract (`schema.py`)

Keep `TOOL_SCHEMAS`, `ToolValidationError`, and `validate_tool_arguments()`.
`validate_tool_arguments(tool_name, arguments)` must return a **fresh,
normalized** mapping or raise `ToolValidationError`:

- `ToolValidationError(tool, errors)` exposes `.tool` (str) and `.errors`
  (list of `{"field", "code", "message"}` dicts). Sort errors by
  `(field, code)`.
- Unknown tool: one error with field `"tool"`, code `"unknown_tool"`.
- Non-mapping arguments: field `"arguments"`, code `"invalid_type"`.
- For `fetch_url`:
  - required fields: `url` (non-empty string) and `timeout_ms`
    (integer strictly greater than 0);
  - optional field: `retries` (integer >= 0, default `1`);
  - any other field is an error with code `"unknown_field"`;
  - integer fields accept an `int` (never `bool`) or a decimal string such as
    `"1500"` / `" 2 "` which is normalized to `int`;
  - missing required field: code `"missing_required"`;
  - wrong type (including bools, floats, non-numeric strings): code
    `"invalid_type"`;
  - out of range (`timeout_ms <= 0`, `retries < 0`): code `"out_of_range"`;
  - non-string `url`: code `"invalid_type"`; empty/whitespace `url`: code
    `"invalid_value"`;
  - the result always contains normalized `url`, `timeout_ms`, and `retries`.
- Do not mutate the input mapping.

## Caller contract (`caller.py`)

Keep `execute_tool_call(tool_call, transport, *, max_attempts=3, repair=None)`
and make it return a structured result dictionary.

- `tool_call` is a mapping with `"name"` (tool name) and `"arguments"`
  (a mapping, a JSON string, or `None`).
- Validate and normalize arguments before invoking `transport(name, arguments)`.
- On validation failure (including invalid JSON, field `"arguments"`, code
  `"invalid_json"`), if `repair` is provided and attempts remain, call
  `repair(errors, arguments)` to obtain replacement arguments and validate
  again. `arguments` passed to `repair` is a copy of the latest parsed mapping
  (or `None` when JSON parsing failed). `attempts` counts validation attempts,
  starting at 1.
- Success returns:
  `{"ok": True, "attempts": n, "name": name, "arguments": normalized, "result": transport_result}`
- Validation failure returns:
  `{"ok": False, "attempts": n, "name": name, "arguments": None, "result": None, "error": {"tool": name, "errors": errors}}`
- Do not call `transport` unless validation succeeds.
- If `transport` raises an exception, return `ok: False` with an error list
  containing `{"field": "transport", "code": "transport_error", "message": str(exc)}`.
- Do not mutate `tool_call` or the caller's argument dictionaries.
