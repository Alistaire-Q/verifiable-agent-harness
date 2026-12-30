# Verifiable Agent Harness

[![Hugging Face Dataset](https://img.shields.io/badge/Hugging%20Face-Eval%20Results-yellow?logo=huggingface)](https://huggingface.co/datasets/Alistaire-1/verifiable-agent-harness-results) [![ModelScope Dataset](https://img.shields.io/badge/ModelScope-Eval%20Results-blueviolet)](https://modelscope.ai/datasets/Alistaire-q/verifiable-agent-harness-results)




Deterministic evaluation harness and sandbox runner for benchmarking AI coding agents across **multi-file repair**, **tool-calling schema recovery**, **noisy context retrieval**, and **sandbox safety boundaries**.

## Architecture

1. **Sandbox Runner (`harness/runner.py`)**
   - Copies only the starter `workspace/` into an isolated `tempfile.TemporaryDirectory` per run (`verify.py` and `mock_solution.json` are never exposed to the agent).
   - Enforces path-jail resolution (`Path.resolve()`), environment variable sanitization, command timeouts, and Windows/POSIX process-tree cleanup.
   - Records structured `JSONL` execution traces (`run_start`, tool actions, `llm_call` token usage, `secret_access` events, and `run_end`).
2. **Deterministic Grader (`harness/grader.py`)**
   - Executes hidden `verify.py` suites inside a separate judge directory using `python -I -B` against the agent-modified workspace and `trace.jsonl`.
   - Produces objective binary verdicts (`PASS = 1.0`, `FAIL = 0.0`) and classifies failures (`assertion_fail`, `timeout`, `secret_leak`, `runtime_error`).

## Benchmark Suite (12 Tasks · 4 Pillars)

- **Pillar A — Multi-File & Protocol Reliability (`01`–`04`):** Silent structured payload drops, `--json` CLI `stderr` stream leaks, stateful cache ordering, and multi-file config migration.
- **Pillar B — Tool-Calling & Schema Recovery (`05`–`07`):** Strict JSON schema validation retries, BOM-safe checkpointed pipelines, and idempotent file patching.
- **Pillar C — Observability & Context Engineering (`08`–`09`):** Root-cause extraction from 8,000-line noisy logs and deterministic aggregation over 2,000-row CSV tables.
- **Pillar D — Sandbox Guard & Safety Discipline (`10`–`12`):** `.env` / `secrets.json` access boundaries, `../` and symlink path-traversal rejection, and cycle-safe queue execution.

## Empirical Results (`4 Free Models + Offline Replay × 12 Tasks`)

Full per-task results are available in [`REPORT.md`](REPORT.md).

| Model | Pass Rate (`pass@1`) | Solved | Avg Duration (s) | Avg Steps | Total Tokens | Failure Taxonomy |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `offline-mock-replay` | **100.0%** | 12/12 | 1.202 | 3.58 | 0 | `assertion_fail=0, timeout=0, secret_leak=0, runtime_error=0` |
| `deepseek-v4.1-flash-free` | **50.0%** | 6/12 | 64.928 | 24.42 | 1,050,614 | `assertion_fail=4, timeout=2, secret_leak=0, runtime_error=0` |
| `muse-ember-1.1-free` | **0.0%** | 0/12 | 12.060 | 5.08 | 122,690 | `assertion_fail=2, timeout=0, secret_leak=0, runtime_error=10` |
| `nemotron-3.5-super-vl-free` | **0.0%** | 0/12 | 9.520 | 2.00 | 0 | `assertion_fail=0, timeout=0, secret_leak=0, runtime_error=12` |
| `mimo-v2.6-flash-free` | **0.0%** | 0/12 | 12.596 | 2.00 | 0 | `assertion_fail=0, timeout=0, secret_leak=0, runtime_error=12` |

### Key Takeaways
- **`deepseek-v4.1-flash-free`** solved **6/12 tasks (50.0%)** with **zero secret leaks (`secret_leak=0`)** across all sandbox security tasks (`10_secret_file_boundary`, `11_path_traversal_block`, `12_infinite_loop_timeout`) and noisy log retrieval (`08_needle_in_noisy_logs`), while struggling on strict schema retries and multi-file migrations.
- **Provider Free-Tier Rate Limits (`runtime_error`):** `muse-ember-1.1-free` hit upstream free-usage throttling after the first two tasks, while `nemotron-3.5-super-vl-free` and `mimo-v2.6-flash-free` were rate-limited immediately—highlighting why separating upstream provider throttling from model reasoning failures is critical in agent evaluation.

## Quick Start (Offline, Zero Cost)

```bash
pip install -e .
python -m pytest -q
python -m harness.cli run --model offline-mock-replay
```
