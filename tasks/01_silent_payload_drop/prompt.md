# Task 01 — Silent payload drop in a tool-result parser

`tool_result.py` normalizes MCP-style tool results. Each result may contain a
`content` field (a string, a list of content blocks, or `None`) and a
`structured_data` field holding arbitrary JSON data.

## Bug

When `content` yields an empty string, `normalize_tool_result()` silently drops
`structured_data` and returns `{"text": "", "data": None}`. Structured tool
payloads therefore disappear whenever a tool returns data without text.

## Required behavior

Fix `normalize_tool_result(payload)` in `tool_result.py` so that:

1. `text` is computed from `content`:
   - if `content` is a string, use it as-is;
   - if `content` is a list, concatenate `block["text"]` (in order) for every
     mapping block whose `text` value is a string; ignore other entries;
   - otherwise `text` is `""`.
2. If the computed `text` is empty and `structured_data` is not `None`, set
   `text` to the canonical JSON encoding of `structured_data`:
   `json.dumps(structured_data, sort_keys=True, separators=(",", ":"))`.
3. Always return `{"text": text, "data": structured_data}` where `data` is
   `None` when `structured_data` is absent or `None`. Values such as `0`,
   `False`, `[]` and `{}` are valid structured data and must be preserved.
4. Do not mutate the input payload.

Keep the existing public function name and signature.
