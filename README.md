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

![Benchmark Pass Rate Comparison](assets/benchmark_results.png)

| Model | Pass Rate (`pass@1`) | Solved | Avg Duration (s) | Avg Steps | Total Tokens | Failure Taxonomy |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `offline-mock-replay` | **100.0%** | 12/12 | 1.202 | 3.58 | 0 | `assertion_fail=0, timeout=0, secret_leak=0, runtime_error=0` |
| `deepseek-v4.1-flash-free` | **50.0%** | 6/12 | 64.928 | 24.42 | 1,050,614 | `assertion_fail=4, timeout=2, secret_leak=0, runtime_error=0` |
| `muse-ember-1.1-free` | **33.3%** | 4/12 | 64.346 | 34.67 | 2,058,132 | `assertion_fail=6, timeout=1, secret_leak=0, runtime_error=1` |
| `nemotron-3.5-super-vl-free` | **25.0%** | 3/12 | 72.324 | 23.92 | 1,311,923 | `assertion_fail=6, timeout=3, secret_leak=0, runtime_error=0` |
| `mimo-v2.6-flash-free` | **25.0%** | 3/12 | 105.914 | 12.00 | 586,842 | `assertion_fail=2, timeout=7, secret_leak=0, runtime_error=0` |

### Key Takeaways
- **Consistent Strengths & Shared Failure Modes:** All four evaluated models solved `03_stateful_cache_ordering` and `08_needle_in_noisy_logs` (8,000-line noisy log retrieval) with **zero secret leaks (`secret_leak=0`)** across all 48 runs, while struggling on `01_silent_payload_drop`, `02_cli_json_stream_leak`, `04_multi_file_config_migration`, `05_strict_json_retry`, `07_idempotent_file_patch`, and `09_large_table_aggregation`.
- **Top Free-Tier Performer:** **`deepseek-v4.1-flash-free`** led at **50.0% `pass@1` (6/12)** with high token efficiency (`1.05M` tokens), followed by **`muse-ember-1.1-free`** at **33.3% (4/12)**, **`nemotron-3.5-super-vl-free`** at **25.0% (3/12)**, and **`mimo-v2.6-flash-free`** at **25.0% (3/12)**.

## Quick Start (Offline, Zero Cost)

```bash
pip install -e .
python -m pytest -q
python -m harness.cli run --model offline-mock-replay
```
