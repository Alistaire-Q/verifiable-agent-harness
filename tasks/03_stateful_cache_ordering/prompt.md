# Task 03 — Stateful cache returns unsorted results on the first call

`resource_pool.py` implements a tiny in-memory resource pool with a cache.
Resources are dictionaries that contain `"kind"` and `"name"` string fields.

## Bug

On a cold cache (the first call to `list_resources()` after construction or
after `add()`), the pool returns the raw insertion order. Once the cache is
warm, subsequent calls return resources sorted by `(kind, name)`. Callers
therefore observe different ordering depending on cache state.

## Required behavior

Fix `ResourcePool` in `resource_pool.py` so that:

1. `list_resources()` always returns resources sorted ascending by
   `(resource.get("kind", ""), resource.get("name", ""))`, whether the cache is
   cold or warm.
2. `list_resources()` returns defensive copies: mutating the returned list or
   mutating any dictionary inside it must not change the pool's cache or
   subsequent results.
3. `add(resource)` copies the incoming resource, invalidates the cache, and the
   next `list_resources()` reflects the new sorted state.
4. Existing public names (`ResourcePool`, `add`, `list_resources`) stay intact.
