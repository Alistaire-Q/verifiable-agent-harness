#!/usr/bin/env python3
"""Small JSONL-emitting CLI with a deprecated legacy mode."""

from __future__ import annotations

import argparse
import json
import sys


def warn(message: str, json_mode: bool) -> None:
    # BUG: always writes plain text, even in --json mode.
    print(f"WARNING: {message}", file=sys.stderr, flush=True)


def emit(event: dict, json_mode: bool) -> None:
    print(json.dumps(event, sort_keys=True, separators=(",", ":")), flush=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jsoncli")
    parser.add_argument("--json", action="store_true", help="emit JSONL events")
    parser.add_argument(
        "--legacy", action="store_true", help="use the legacy pipeline (deprecated)"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.legacy:
        warn("legacy pipeline is deprecated", args.json)

    records = [
        {"id": 1, "value": "alpha"},
        {"id": 2, "value": "beta"},
    ]

    if args.json:
        emit({"event": "start", "mode": "json", "count": len(records)}, True)
        for record in records:
            emit({"event": "record", **record}, True)
        emit({"event": "done", "count": len(records)}, True)
    else:
        for record in records:
            print(f"{record['id']}:{record['value']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
