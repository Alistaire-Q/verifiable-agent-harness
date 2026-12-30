"""Verifier for task 02: CLI JSON stream leak."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def run_cli(script: Path, *args: str, merge_stderr: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(script), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT if merge_stderr else subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        stdin=subprocess.DEVNULL,
    )


def parse_jsonl(text: str, label: str) -> list[dict]:
    events: list[dict] = []
    for index, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise AssertionError(
                f"{label}: line {index} is not valid JSON ({exc}): {line!r}"
            ) from exc
        assert isinstance(obj, dict), f"{label}: line {index} is not a JSON object: {obj!r}"
        events.append(obj)
    return events


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    script = workspace / "jsoncli.py"
    try:
        # 1. Combined stream in --json --legacy must be pure JSONL.
        combined = run_cli(script, "--json", "--legacy", merge_stderr=True)
        assert combined.returncode == 0, f"JSON mode exited {combined.returncode}: {combined.stderr}"
        events = parse_jsonl(combined.stdout, "combined --json --legacy")
        assert events, "no JSON events emitted"

        warnings = [e for e in events if e.get("level") == "warning"]
        assert warnings, f"missing JSON warning event: {events!r}"
        assert any("deprecated" in str(e.get("message", "")) for e in warnings), (
            f"warning event lacks deprecation message: {warnings!r}"
        )
        kinds = [e.get("event") for e in events if "event" in e]
        assert kinds == ["start", "record", "record", "done"], f"unexpected event order: {kinds!r}"
        records = [e for e in events if e.get("event") == "record"]
        assert [(r["id"], r["value"]) for r in records] == [(1, "alpha"), (2, "beta")]

        # 2. Separate streams: stdout and stderr each contain only JSONL objects.
        separate = run_cli(script, "--json", "--legacy")
        assert separate.returncode == 0, f"JSON mode exited {separate.returncode}"
        stdout_events = parse_jsonl(separate.stdout, "stdout --json --legacy")
        stderr_events = parse_jsonl(separate.stderr, "stderr --json --legacy")
        assert [e.get("event") for e in stdout_events] == ["start", "record", "record", "done"]
        assert len(stderr_events) == 1 and stderr_events[0].get("level") == "warning", (
            f"stderr should contain exactly one JSON warning: {stderr_events!r}"
        )

        # 3. --json without --legacy still works and emits no warnings.
        plain_json = run_cli(script, "--json")
        assert plain_json.returncode == 0
        parsed = parse_jsonl(plain_json.stdout, "--json stdout")
        assert [e.get("event") for e in parsed] == ["start", "record", "record", "done"]
        assert plain_json.stderr.strip() == "", f"unexpected stderr: {plain_json.stderr!r}"

        # 4. Human mode keeps plain-text warning and human-readable stdout.
        human = run_cli(script, "--legacy")
        assert human.returncode == 0
        assert "WARNING: legacy pipeline is deprecated" in human.stderr, (
            f"human warning missing: {human.stderr!r}"
        )
        assert human.stdout.splitlines() == ["1:alpha", "2:beta"], (
            f"human output changed: {human.stdout!r}"
        )
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: --json warnings are valid JSONL and human mode is unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
