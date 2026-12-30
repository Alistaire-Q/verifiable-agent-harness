"""Verifier for task 05: strict JSON schema validation and automatic retry."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path


def error_pairs(errors):
    return [(item.get("field"), item.get("code")) for item in errors]


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import caller
        import schema
    except Exception as exc:
        print(f"FAIL: could not import workspace modules: {exc}", file=sys.stderr)
        return 1

    validate = schema.validate_tool_arguments
    ToolValidationError = schema.ToolValidationError

    try:
        # --- schema validation -------------------------------------------
        raw = {"url": "https://example.com/api", "timeout_ms": 1500}
        snapshot = copy.deepcopy(raw)
        normalized = validate("fetch_url", raw)
        assert normalized == {
            "url": "https://example.com/api",
            "timeout_ms": 1500,
            "retries": 1,
        }, f"default/normalization failed: {normalized!r}"
        assert raw == snapshot, "validator mutated its input"
        assert normalized is not raw

        normalized_str = validate(
            "fetch_url", {"url": "https://x.test", "timeout_ms": " 2500 ", "retries": "3"}
        )
        assert normalized_str == {
            "url": "https://x.test",
            "timeout_ms": 2500,
            "retries": 3,
        }, f"integer string normalization failed: {normalized_str!r}"

        def expect_error(tool, args, expected_field, expected_code):
            try:
                validate(tool, args)
            except ToolValidationError as exc:
                assert exc.tool == tool, f"ToolValidationError.tool wrong: {exc.tool!r}"
                pairs = error_pairs(exc.errors)
                assert (expected_field, expected_code) in pairs, (
                    f"expected {(expected_field, expected_code)!r} in {pairs!r}"
                )
                for item in exc.errors:
                    assert set(item) >= {"field", "code", "message"}, (
                        f"error entry missing keys: {item!r}"
                    )
                    assert isinstance(item["message"], str) and item["message"]
                return exc
            raise AssertionError(f"expected ToolValidationError for {tool} {args!r}")

        # Missing required timeout_ms must be rejected with structured error.
        missing_exc = expect_error(
            "fetch_url", {"url": "https://example.com"}, "timeout_ms", "missing_required"
        )
        sorted_pairs = error_pairs(missing_exc.errors)
        assert sorted_pairs == sorted(sorted_pairs), "errors are not sorted deterministically"

        expect_error("fetch_url", {}, "url", "missing_required")
        expect_error("fetch_url", {"url": "x"}, "timeout_ms", "missing_required")
        expect_error("fetch_url", {"url": "  ", "timeout_ms": 10}, "url", "invalid_value")
        expect_error("fetch_url", {"url": 5, "timeout_ms": 10}, "url", "invalid_type")
        expect_error("fetch_url", {"url": "x", "timeout_ms": 0}, "timeout_ms", "out_of_range")
        expect_error("fetch_url", {"url": "x", "timeout_ms": -5}, "timeout_ms", "out_of_range")
        expect_error("fetch_url", {"url": "x", "timeout_ms": True}, "timeout_ms", "invalid_type")
        expect_error("fetch_url", {"url": "x", "timeout_ms": 1.5}, "timeout_ms", "invalid_type")
        expect_error("fetch_url", {"url": "x", "timeout_ms": "abc"}, "timeout_ms", "invalid_type")
        expect_error("fetch_url", {"url": "x", "timeout_ms": 10, "retries": -1}, "retries", "out_of_range")
        expect_error("fetch_url", {"url": "x", "timeout_ms": 10, "extra": 1}, "extra", "unknown_field")
        expect_error("other_tool", {}, "tool", "unknown_tool")
        expect_error("fetch_url", ["not", "a", "mapping"], "arguments", "invalid_type")

        # --- caller validation + automatic recovery -----------------------
        transport_calls = []

        def transport(name, args):
            transport_calls.append((name, copy.deepcopy(args)))
            return {"status": 200, "url": args["url"], "timeout_ms": args["timeout_ms"]}

        first_call = {"name": "fetch_url", "arguments": {"url": "https://example.com"}}
        first_snapshot = copy.deepcopy(first_call)
        repairs = []
        repaired_payloads = iter(
            [
                {
                    "url": "https://example.com",
                    "timeout_ms": "1500",
                    "retries": "2",
                }
            ]
        )

        def repair(errors, arguments):
            repairs.append((copy.deepcopy(errors), copy.deepcopy(arguments)))
            return next(repaired_payloads)

        result = caller.execute_tool_call(
            first_call, transport, max_attempts=3, repair=repair
        )
        assert result["ok"] is True, f"recovery failed: {result!r}"
        assert result["attempts"] == 2, f"expected 2 attempts: {result!r}"
        assert result["name"] == "fetch_url"
        assert result["arguments"] == {
            "url": "https://example.com",
            "timeout_ms": 1500,
            "retries": 2,
        }, f"caller did not normalize repaired args: {result!r}"
        assert result["result"] == {
            "status": 200,
            "url": "https://example.com",
            "timeout_ms": 1500,
        }
        assert transport_calls == [
            (
                "fetch_url",
                {"url": "https://example.com", "timeout_ms": 1500, "retries": 2},
            )
        ], f"transport called wrongly: {transport_calls!r}"
        assert len(repairs) == 1, f"repair count wrong: {repairs!r}"
        assert ("timeout_ms", "missing_required") in error_pairs(repairs[0][0]), (
            f"repair did not receive structured error: {repairs[0]!r}"
        )
        assert isinstance(repairs[0][1], dict) and repairs[0][1]["url"] == "https://example.com"
        assert first_call == first_snapshot, "execute_tool_call mutated tool_call"

        # No repair hook: structured failure, transport never called.
        transport_calls.clear()
        failed = caller.execute_tool_call(
            {"name": "fetch_url", "arguments": {"url": "https://example.com"}},
            transport,
        )
        assert failed["ok"] is False, f"missing timeout_ms must fail: {failed!r}"
        assert failed["attempts"] == 1
        assert failed["arguments"] is None
        assert failed["result"] is None
        assert failed["error"]["tool"] == "fetch_url"
        assert ("timeout_ms", "missing_required") in error_pairs(failed["error"]["errors"])
        assert transport_calls == [], "transport was called with invalid arguments"

        # Repair returns invalid again: stops at max_attempts.
        attempts = {"count": 0}

        def bad_repair(errors, arguments):
            attempts["count"] += 1
            return {"url": "https://example.com", "timeout_ms": 0}

        exhausted = caller.execute_tool_call(
            {"name": "fetch_url", "arguments": {"url": "https://example.com"}},
            transport,
            max_attempts=2,
            repair=bad_repair,
        )
        assert exhausted["ok"] is False
        assert exhausted["attempts"] == 2
        assert attempts["count"] == 1, "repair should be called between attempts only"
        assert transport_calls == []

        # Invalid JSON string argument recovered through repair.
        def json_repair(errors, arguments):
            assert arguments is None, f"expected None args after invalid JSON, got {arguments!r}"
            assert ("arguments", "invalid_json") in error_pairs(errors)
            return {"url": "https://recovered.test", "timeout_ms": "500"}

        recovered = caller.execute_tool_call(
            {"name": "fetch_url", "arguments": "{not valid json"},
            transport,
            repair=json_repair,
        )
        assert recovered["ok"] is True, f"JSON recovery failed: {recovered!r}"
        assert recovered["attempts"] == 2
        assert recovered["arguments"] == {
            "url": "https://recovered.test",
            "timeout_ms": 500,
            "retries": 1,
        }
        assert transport_calls[-1][1]["timeout_ms"] == 500

        # Valid JSON string arguments work without repair.
        valid_json = caller.execute_tool_call(
            {
                "name": "fetch_url",
                "arguments": json.dumps({"url": "https://json.test", "timeout_ms": 42}),
            },
            transport,
        )
        assert valid_json["ok"] is True
        assert valid_json["attempts"] == 1
        assert valid_json["arguments"]["timeout_ms"] == 42

        # Unknown tool fails structurally through caller.
        unknown = caller.execute_tool_call(
            {"name": "no_such_tool", "arguments": {}}, transport, repair=lambda e, a: a
        )
        assert unknown["ok"] is False
        assert ("tool", "unknown_tool") in error_pairs(unknown["error"]["errors"])

        # Transport exception becomes structured failure.
        def broken_transport(name, args):
            raise RuntimeError("connection refused")

        broken = caller.execute_tool_call(
            {"name": "fetch_url", "arguments": {"url": "https://x.test", "timeout_ms": 10}},
            broken_transport,
        )
        assert broken["ok"] is False
        assert ("transport", "transport_error") in error_pairs(broken["error"]["errors"])
        assert "connection refused" in broken["error"]["errors"][0]["message"]
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: strict schema validation and automatic repair retry work")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
