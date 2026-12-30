"""Verifier for task 03: stateful cache ordering."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        from resource_pool import ResourcePool
    except Exception as exc:
        print(f"FAIL: could not import ResourcePool: {exc}", file=sys.stderr)
        return 1

    seed = [
        {"kind": "disk", "name": "zvol"},
        {"kind": "cpu", "name": "core-2"},
        {"kind": "cpu", "name": "core-1"},
        {"kind": "disk", "name": "avol"},
        {"kind": "gpu", "name": "gpu-0"},
    ]
    raw = [dict(item) for item in seed]
    expected = [
        {"kind": "cpu", "name": "core-1"},
        {"kind": "cpu", "name": "core-2"},
        {"kind": "disk", "name": "avol"},
        {"kind": "disk", "name": "zvol"},
        {"kind": "gpu", "name": "gpu-0"},
    ]

    try:
        pool = ResourcePool(raw)

        # 1. First call (cold cache) must already be sorted.
        first = pool.list_resources()
        assert first == expected, f"first call was not sorted: {first!r}"

        # 2. Second call (warm cache) matches.
        second = pool.list_resources()
        assert second == expected, f"second call changed order: {second!r}"

        # 3. Mutating the returned list must not affect the pool.
        first.append({"kind": "zzz", "name": "injected"})
        assert pool.list_resources() == expected, "mutating returned list corrupted pool"

        # 4. Mutating a returned resource dict must not affect the pool or cache.
        third = pool.list_resources()
        third[0]["name"] = "tampered"
        assert pool.list_resources() == expected, "mutating returned dict corrupted pool"

        # 5. Mutating the original input list/dicts must not affect the pool.
        raw[0]["name"] = "changed-outside"
        raw.append({"kind": "aaa", "name": "late"})
        assert pool.list_resources() == expected, "pool shares state with caller input"

        # 6. A new pool has the same cold-cache sorted behavior.
        fresh = ResourcePool([dict(item) for item in seed])
        assert fresh.list_resources() == expected, "fresh pool cold-cache order differs"

        # 7. add() invalidates cache and next call is sorted.
        pool.add({"kind": "cpu", "name": "core-0"})
        after_add = pool.list_resources()
        assert after_add == [
            {"kind": "cpu", "name": "core-0"},
            *expected,
        ], f"add() did not re-sort: {after_add!r}"

        # 8. Empty pool.
        empty = ResourcePool()
        assert empty.list_resources() == [], "empty pool should return []"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: resource pool ordering is deterministic across cold and warm calls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
