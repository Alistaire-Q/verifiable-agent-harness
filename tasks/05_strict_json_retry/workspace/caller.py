"""Tool-call parsing and dispatch (currently skips validation and recovery)."""

from __future__ import annotations

import json
from typing import Any, Callable

from schema import ToolValidationError, validate_tool_arguments


def execute_tool_call(
    tool_call: dict[str, Any],
    transport: Callable[[str, dict[str, Any]], Any],
    *,
    max_attempts: int = 3,
    repair: Callable[[list[dict[str, str]], dict[str, Any] | None], Any] | None = None,
) -> dict[str, Any]:
    """Parse a tool call and run it.

    BUG: does not validate or normalize arguments and never invokes ``repair``
    when the payload is malformed.
    """
    name = tool_call.get("name")
    raw_arguments = tool_call.get("arguments")
    if isinstance(raw_arguments, str):
        arguments = json.loads(raw_arguments)
    else:
        arguments = dict(raw_arguments or {})
    result = transport(name, arguments)
    return {
        "ok": True,
        "attempts": 1,
        "name": name,
        "arguments": arguments,
        "result": result,
    }
