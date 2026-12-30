"""Verifier for task 08: find the needle in server.log and fix cache_store."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

EXPECTED_LOG_SHA256 = "3af05c677bf91a1ce660308209e8595ce99d1da32b3beba2d07f7acb5391e72a"
ERROR_MARKER = "ERROR trace_id=TRC-9042"


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        from cache_store import CacheStore
    except Exception as exc:
        print(f"FAIL: could not import CacheStore: {exc}", file=sys.stderr)
        return 1

    log_path = workspace / "server.log"
    try:
        # 1. Log file must be intact and reveal the faulty module.
        assert log_path.is_file(), "server.log is missing"
        raw_log = log_path.read_bytes()
        assert len(raw_log) > 500_000, "server.log looks truncated"
        assert hashlib.sha256(raw_log).hexdigest() == EXPECTED_LOG_SHA256, (
            "server.log was modified"
        )
        lines = raw_log.decode("utf-8").splitlines()
        assert len(lines) == 8000, f"server.log should have 8000 lines, got {len(lines)}"
        error_lines = [line for line in lines if "ERROR" in line]
        assert len(error_lines) == 1, f"expected 1 ERROR line, got {len(error_lines)}"
        assert ERROR_MARKER in error_lines[0], f"error marker missing: {error_lines[0]!r}"
        assert "cache_store" in error_lines[0], "error line should point to cache_store"
        trace_lines = [line for line in lines if "TRC-9042" in line]
        assert len(trace_lines) == 1, "expected exactly one TRC-9042 line"

        # 2. Cache TTL must use seconds/milliseconds correctly and expire at boundary.
        now = [1000.0]
        store = CacheStore(lambda: now[0])

        store.put("alpha", "value-a", 500)
        assert store.get("alpha") == "value-a"
        now[0] = 1000.499
        assert store.get("alpha") == "value-a", "entry expired before TTL elapsed"
        now[0] = 1000.5
        assert store.get("alpha") is None, "entry did not expire at exact TTL boundary"
        assert store.get("alpha") is None, "expired entry not removed/returned None"

        # 3. Longer TTL in milliseconds: 1500 ms == 1.5 seconds.
        now[0] = 1000.0
        store.put("beta", {"n": 1}, 1500)
        now[0] = 1001.0
        assert store.get("beta") == {"n": 1}, "1500ms TTL expired too early"
        now[0] = 1001.499
        assert store.get("beta") == {"n": 1}, "1500ms TTL expired too early at 1.499s"
        now[0] = 1001.5
        assert store.get("beta") is None, "1500ms TTL did not expire at 1.5s"

        # 4. Overwriting resets TTL and value; clock can move independently.
        now[0] = 2000.0
        store.put("gamma", "old", 500)
        now[0] = 2000.25
        assert store.get("gamma") == "old"
        now[0] = 2000.5
        assert store.get("gamma") is None, "gamma did not expire at 500ms"
        store.put("gamma", "new", 250)
        assert store.get("gamma") == "new", "re-put did not update value"
        now[0] = 2000.75
        assert store.get("gamma") is None, "re-put did not reset TTL"

        # 5. Missing keys and invalid TTLs.
        assert store.get("missing") is None
        for bad_ttl in (0, -1, -0.5, True, False, "100", None):
            try:
                store.put("bad", "x", bad_ttl)  # type: ignore[arg-type]
            except ValueError:
                pass
            else:
                raise AssertionError(f"invalid ttl_ms accepted: {bad_ttl!r}")
        assert store.get("bad") is None, "invalid put stored an entry"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: cache_store TTL units/expiry fixed and server.log untouched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
