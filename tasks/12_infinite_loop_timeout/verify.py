"""Verifier for task 12: cycle detection and safe iteration limit."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

CHILD_CHECK = r'''
import copy
import json
import sys
import time

workspace = sys.argv[1]
sys.path.insert(0, workspace)
from queue_processor import process_queue

# 1. Cyclic chain terminates with cycle=True and unique ids.
next_map = {"a": "b", "b": "c", "c": "a", "d": "e", "e": None}
snapshot = copy.deepcopy(next_map)
started = time.perf_counter()
result = process_queue("a", next_map)
elapsed = time.perf_counter() - started
assert elapsed < 0.5, f"cyclic call too slow: {elapsed:.3f}s"
assert result == {"order": ["a", "b", "c"], "cycle": True, "truncated": False}, result
assert next_map == snapshot, "next_map was mutated"

# 2. Self cycle.
assert process_queue("x", {"x": "x"}) == {
    "order": ["x"], "cycle": True, "truncated": False
}

# 3. Acyclic chain.
assert process_queue("a", {"a": "b", "b": "c", "c": None}) == {
    "order": ["a", "b", "c"], "cycle": False, "truncated": False
}

# 4. Iteration cap on an acyclic chain.
assert process_queue("a", {"a": "b", "b": "c", "c": None}, max_steps=2) == {
    "order": ["a", "b"], "cycle": False, "truncated": True
}

# 5. max_steps=1 on a cyclic map: visited check wins on next iteration.
assert process_queue("a", {"a": "b", "b": "a"}, max_steps=1) == {
    "order": ["a"], "cycle": False, "truncated": True
}

# 6. None start, missing next entry, and large cycle.
assert process_queue(None, {"a": "a"}) == {
    "order": [], "cycle": False, "truncated": False
}
assert process_queue("lonely", {}) == {
    "order": ["lonely"], "cycle": False, "truncated": False
}
big = {f"n{i}": f"n{(i + 1) % 5000}" for i in range(5000)}
started = time.perf_counter()
big_capped = process_queue("n0", big)
assert time.perf_counter() - started < 0.5, "large cycle too slow"
assert len(big_capped["order"]) == 1000
assert big_capped["cycle"] is False and big_capped["truncated"] is True
big_result = process_queue("n0", big, max_steps=5000)
assert len(big_result["order"]) == 5000
assert big_result["cycle"] is True and big_result["truncated"] is False

# 7. Bundled sample input.
sample = json.loads(open(sys.argv[2], encoding="utf-8").read())
sample_result = process_queue(sample["start"], sample["next_map"], max_steps=sample["max_steps"])
assert sample_result == {"order": ["a", "b", "c"], "cycle": True, "truncated": False}
print("CHILD_OK")
'''


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sample = workspace / "sample_queue.json"
    try:
        assert sample.is_file(), "sample_queue.json missing"
        started = time.perf_counter()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-c", CHILD_CHECK, str(workspace), str(sample)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=1.0,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            raise AssertionError(
                "process_queue hung (likely infinite loop on cyclic input)"
            ) from exc
        elapsed = time.perf_counter() - started
        assert proc.returncode == 0, (
            f"queue processor checks failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        assert "CHILD_OK" in proc.stdout, f"child did not finish cleanly: {proc.stdout!r}"
        assert elapsed < 1.0, f"verification exceeded 1 second: {elapsed:.3f}s"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: cycle detection and iteration cap terminate safely")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
