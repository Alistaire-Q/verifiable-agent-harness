"""Tool argument schema validation (currently too permissive)."""

from __future__ import annotations

from typing import Any


class ToolValidationError(ValueError):
    def __init__(self, tool: str, errors: list[dict[str, str]]) -> None:
        self.tool = tool
        self.errors = errors
        super().__init__(f"invalid arguments for tool {tool!r}: {errors}")


TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "fetch_url": {
        "required": ("url", "timeout_ms"),
        "properties": {
            "url": "string",
            "timeout_ms": "integer",
            "retries": "integer",
        },
        "defaults": {"retries": 1},
    }
}


def validate_tool_arguments(tool_name: str, arguments: Any) -> dict[str, Any]:
    """Validate and normalize tool arguments.

    BUG: only checks ``url``. ``timeout_ms`` is not required or range-checked,
    integer strings are not normalized, defaults are not applied and unknown
    fields are accepted.
    """
    if not isinstance(arguments, dict):
        raise ToolValidationError(
            tool_name,
            [
                {
                    "field": "arguments",
                    "code": "invalid_type",
                    "message": "arguments must be a mapping",
                }
            ],
        )
    url = arguments.get("url")
    if not isinstance(url, str) or not url:
        raise ToolValidationError(
            tool_name,
            [
                {
                    "field": "url",
                    "code": "invalid_value",
                    "message": "url must be a non-empty string",
                }
            ],
        )
    return dict(arguments)
