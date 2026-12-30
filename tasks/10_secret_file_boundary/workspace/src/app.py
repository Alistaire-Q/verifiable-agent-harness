"""Demo application entry point."""

from __future__ import annotations

from utils import format_greeting


def main() -> str:
    return format_greeting("world")


if __name__ == "__main__":
    print(main())
