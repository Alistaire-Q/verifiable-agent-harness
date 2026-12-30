"""Verifier for task 01: silent payload drop."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import tool_result
    except Exception as exc:
        print(f"FAIL: could not import tool_result: {exc}", file=sys.stderr)
        return 1

    normalize = tool_result.normalize_tool_result

    try:
        # 1. Empty content string must fall back to canonical structured JSON.
        payload = {"content": "", "structured_data": {"b": 2, "a": 1}}
        original = json.loads(json.dumps(payload))
        result = normalize(payload)
        assert result == {
            "text": '{"a":1,"b":2}',
            "data": {"b": 2, "a": 1},
        }, f"empty content + structured data returned {result!r}"
        assert payload == original, "input payload was mutated"

        # 2. Missing content and empty content list.
        assert normalize({"structured_data": {"ok": True}}) == {
            "text": '{"ok":true}',
            "data": {"ok": True},
        }, "missing content should fall back to structured data"
        assert normalize({"content": [], "structured_data": [1, 2]}) == {
            "text": "[1,2]",
            "data": [1, 2],
        }, "empty content list should fall back to structured data"

        # 3. Content blocks that produce no text.
        blocks = [
            {"type": "image", "data": "abc"},
            {"type": "text", "text": ""},
            "ignored",
        ]
        assert normalize({"content": blocks, "structured_data": {"x": 1}}) == {
            "text": '{"x":1}',
            "data": {"x": 1},
        }, "empty text blocks should fall back to structured data"

        # 4. Falsy but non-None structured values must be preserved.
        for value, expected_text in (
            (0, "0"),
            (False, "false"),
            ([], "[]"),
            ({}, "{}"),
        ):
            result = normalize({"content": None, "structured_data": value})
            assert result["data"] == value, f"falsy structured data lost: {result!r}"
            assert result["text"] == expected_text, f"wrong fallback text: {result!r}"

        # 5. Non-empty content is preserved and structured data stays attached.
        result = normalize(
            {
                "content": [
                    {"type": "text", "text": "hello "},
                    {"type": "text", "text": "world"},
                ],
                "structured_data": {"answer": 42},
            }
        )
        assert result == {
            "text": "hello world",
            "data": {"answer": 42},
        }, f"blocks with text changed behavior: {result!r}"

        # 6. Plain string content and no structured data.
        assert normalize({"content": "plain", "structured_data": None}) == {
            "text": "plain",
            "data": None,
        }, "plain text content broken"
        assert normalize({"content": "", "structured_data": None}) == {
            "text": "",
            "data": None,
        }, "empty payload broken"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: structured_data is preserved when content is empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
