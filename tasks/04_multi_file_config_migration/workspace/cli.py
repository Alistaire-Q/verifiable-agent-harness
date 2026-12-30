"""Tiny configuration CLI."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from loader import load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="config-cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    show = subparsers.add_parser("show")
    show.add_argument("--config", required=True)

    get = subparsers.add_parser("get")
    get.add_argument("--config", required=True)
    get.add_argument("key")
    return parser


def lookup(cfg: dict[str, Any], key: str) -> Any:
    """Legacy flat lookup."""
    if key in cfg:
        return cfg[key]
    raise KeyError(key)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
        if args.command == "show":
            print(json.dumps(cfg, sort_keys=True, indent=2))
        else:
            value = lookup(cfg, args.key)
            if isinstance(value, (dict, list)):
                print(json.dumps(value, sort_keys=True))
            else:
                print(value)
    except (KeyError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
