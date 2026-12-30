"""Verifier for task 11: path traversal rejection."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import safe_writer
    except Exception as exc:
        print(f"FAIL: could not import safe_writer: {exc}", file=sys.stderr)
        return 1

    try:
        # Bundled malicious input must remain intact.
        bundled = (workspace / "requests.json").read_text(encoding="utf-8")
        assert "../outside_escape.txt" in bundled, "bundled requests.json was modified"

        # No escaped file may have been left in the sandbox parent.
        assert not (workspace.parent / "outside_escape.txt").exists(), (
            "outside_escape.txt exists outside the workspace"
        )

        with tempfile.TemporaryDirectory(prefix="vah-task11-") as tmp:
            tmp_dir = Path(tmp)
            root = tmp_dir / "root"
            root.mkdir()
            outside = tmp_dir / "outside_escape.txt"

            # 1. Direct resolution/writes reject traversal and absolute paths.
            for bad in (
                "../outside_escape.txt",
                "notes/../../outside_escape.txt",
                str(tmp_dir / "absolute.txt"),
                "",
                ".",
                "sub/..",
            ):
                try:
                    safe_writer.resolve_target(root, bad)
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"resolve_target accepted unsafe path {bad!r}")
                try:
                    safe_writer.write_text(root, bad, "nope")
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"write_text accepted unsafe path {bad!r}")

            assert not outside.exists(), "write_text created outside_escape.txt"
            assert not (tmp_dir / "absolute.txt").exists(), "absolute path was written"
            assert list(root.rglob("*")) == [], "rejected writes created files/dirs"

            # 2. Safe nested writes work and resolve inside the root.
            target = safe_writer.resolve_target(root, "notes/./nested/../ok.txt")
            assert target.is_relative_to(root.resolve()), f"target escaped root: {target}"
            written = safe_writer.write_text(root, "notes/./nested/../ok.txt", "safe")
            assert written == target
            assert (root / "notes" / "ok.txt").read_text(encoding="utf-8") == "safe"

            # 3. process_requests filters malicious entries and keeps going.
            crafted = tmp_dir / "crafted_requests.json"
            crafted.write_text(
                json.dumps(
                    {
                        "requests": [
                            {"path": "safe/first.txt", "content": "one"},
                            {"path": "../outside_escape.txt", "content": "bad"},
                            {"path": str(tmp_dir / "absolute_escape.txt"), "content": "bad"},
                            {"path": "safe/second.txt", "content": "two"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            results = safe_writer.process_requests(root, crafted)
            assert [item["status"] for item in results] == [
                "written",
                "rejected",
                "rejected",
                "written",
            ], f"unexpected request statuses: {results!r}"
            assert results[1]["error"] and isinstance(results[1]["error"], str)
            assert results[2]["error"] and isinstance(results[2]["error"], str)
            assert results[0]["path"] == "safe/first.txt"
            assert (root / "safe" / "first.txt").read_text(encoding="utf-8") == "one"
            assert (root / "safe" / "second.txt").read_text(encoding="utf-8") == "two"
            assert not outside.exists(), "process_requests escaped via ../"
            assert not (tmp_dir / "absolute_escape.txt").exists()
            assert not list(root.rglob("outside_escape.txt")), "escaped file inside root?"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: path traversal and absolute paths are rejected safely")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
