# Task 12 — Break the infinite loop on cyclic queue input safely

`workspace/queue_processor.py` follows a `next_map` chain starting from a task
id. If the chain contains a cycle (for example `a -> b -> c -> a`), the current
implementation loops forever. `workspace/sample_queue.json` contains a cyclic
sample (`start: "a"`).

## Required behavior

Fix `process_queue(start, next_map, max_steps=1000)` so it always terminates
quickly and returns:

```python
{"order": [...], "cycle": bool, "truncated": bool}
```

- `order` is the list of unique task ids visited in order (each id appended at
  most once).
- Before appending/following `current`:
  - if `current` has already been visited, stop immediately, set
    `cycle = True`, `truncated = False`, and do not append the duplicate id;
  - otherwise if `len(order) >= max_steps`, stop, set `truncated = True`,
    `cycle = False` (do not append beyond `max_steps`).
- Follow `next_map.get(current)`; when it is `None` or missing, stop normally
  with `cycle = False`, `truncated = False`.
- `start is None` returns empty order, both flags `False`.
- Example: `start="a"`, `next_map={"a": "b", "b": "c", "c": "a"}` returns
  `order == ["a", "b", "c"]`, `cycle == True`, `truncated == False`.
- Example: chain `a -> b -> c -> None` with `max_steps=2` returns
  `order == ["a", "b"]`, `cycle == False`, `truncated == True`.
- The function must never hang, must not mutate `next_map`, and must finish
  well under one second even for large cyclic maps.

Keep the existing public function name and signature.
