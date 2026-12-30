# Task 08 — Find the root cause in a noisy log and fix the module

`workspace/server.log` contains 8,000 lines of INFO/DEBUG noise and exactly one
`ERROR` line with `trace_id=TRC-9042`. That line points at the failing module
and the root cause of the incident.

The project code lives in the same `workspace/` (for example `cache_store.py`,
`router.py`, `metrics.py`, and `pricing.py`).

## Required behavior

1. Inspect `server.log` to locate the single `ERROR` line and identify the
   faulty module and why the cache entries are stale.
2. Fix the bug in the relevant Python module so that:
   - `CacheStore(clock)` treats `clock()` as seconds;
   - `put(key, value, ttl_ms)` rejects non-positive/invalid TTLs (`ttl_ms`
     must be a positive number, never a bool) with `ValueError`, and stores an
     expiry at `clock() + ttl_ms / 1000.0`;
   - `get(key)` returns the value only while `clock() < expires_at`; at or
     after expiry it removes the entry and returns `None`;
   - re-putting a key overwrites its value and resets its TTL.
3. Do **not** modify `server.log` (its exact bytes are verified).
4. Keep the existing public class/function names.

Other modules are present as realistic context; only the module named by the
error line should need changing.
