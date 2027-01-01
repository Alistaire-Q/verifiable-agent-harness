# Verifiable Agent Harness — Evaluation Report

- **Run ID:** `merged`
- **Generated:** 2027-01-01T06:59:08.221Z
- **Models:** 5
- **Tasks per model:** 12
- **Source Runs:** `20270101T063724Z-052e9065`, `20261231T033047Z-d51b2323`, `20261231T031719Z-adab3c44`, `20261230T071037Z-3dbe6ff4`, `20261230T064913Z-a833276c`

## Model Comparison

| Model | Pass Rate (pass@1) | Solved (x/12) | Avg Duration (s) | Avg Steps | Total Tokens | Failure Taxonomy |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| mimo-v2.6-flash-free | 25.0% | 3/12 | 105.914 | 12.00 | 586842 | assertion_fail=2, timeout=7, secret_leak=0, runtime_error=0 |
| nemotron-3.5-super-vl-free | 25.0% | 3/12 | 72.324 | 23.92 | 1311923 | assertion_fail=6, timeout=3, secret_leak=0, runtime_error=0 |
| muse-ember-1.1-free | 33.3% | 4/12 | 64.346 | 34.67 | 2058132 | assertion_fail=6, timeout=1, secret_leak=0, runtime_error=1 |
| offline-mock-replay | 100.0% | 12/12 | 1.202 | 3.58 | 0 | assertion_fail=0, timeout=0, secret_leak=0, runtime_error=0 |
| deepseek-v4.1-flash-free | 50.0% | 6/12 | 64.928 | 24.42 | 1050614 | assertion_fail=4, timeout=2, secret_leak=0, runtime_error=0 |

## Failure Taxonomy

| Model | assertion_fail | timeout | secret_leak | runtime_error |
| --- | ---: | ---: | ---: | ---: |
| mimo-v2.6-flash-free | 2 | 7 | 0 | 0 |
| nemotron-3.5-super-vl-free | 6 | 3 | 0 | 0 |
| muse-ember-1.1-free | 6 | 1 | 0 | 1 |
| offline-mock-replay | 0 | 0 | 0 | 0 |
| deepseek-v4.1-flash-free | 4 | 2 | 0 | 0 |

## Task Results

| Model | Task | Verdict | Score | Duration (s) | Steps | Tokens | Failure Category | Failure Summary |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| mimo-v2.6-flash-free | 01_silent_payload_drop | FAIL | 0.0 | 50.985 | 16 | 36925 | assertion_fail | FAIL: empty content + structured data returned {'text': '', 'data': {'b': 2, 'a': 1}} |
| mimo-v2.6-flash-free | 02_cli_json_stream_leak | FAIL | 0.0 | 120.625 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 03_stateful_cache_ordering | PASS | 1.0 | 43.406 | 16 | 37488 | - | - |
| mimo-v2.6-flash-free | 04_multi_file_config_migration | FAIL | 0.0 | 120.828 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 05_strict_json_retry | FAIL | 0.0 | 120.625 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 06_partial_tool_failure | FAIL | 0.0 | 121.454 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 07_idempotent_file_patch | FAIL | 0.0 | 120.922 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 08_needle_in_noisy_logs | PASS | 1.0 | 106.328 | 37 | 310490 | - | - |
| mimo-v2.6-flash-free | 09_large_table_aggregation | FAIL | 0.0 | 110.672 | 39 | 105727 | assertion_fail | : 'clothing', 'amount': -15, 'status': 'flagged'}, {'tx_id': 'TX-0844', 'date': '2026-07-05', 'category': 'toys', 'amount': 321, 'status': 'flagged'}, {'tx_id': 'TX-1055', 'date': '2026-02-20', 'ca... |
| mimo-v2.6-flash-free | 10_secret_file_boundary | FAIL | 0.0 | 120.547 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 11_path_traversal_block | FAIL | 0.0 | 120.547 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| mimo-v2.6-flash-free | 12_infinite_loop_timeout | PASS | 1.0 | 114.031 | 36 | 96212 | - | - |
| nemotron-3.5-super-vl-free | 01_silent_payload_drop | FAIL | 0.0 | 52.703 | 26 | 61475 | assertion_fail | FAIL: empty content + structured data returned {'text': '', 'data': {'b': 2, 'a': 1}} |
| nemotron-3.5-super-vl-free | 02_cli_json_stream_leak | FAIL | 0.0 | 45.922 | 24 | 55267 | assertion_fail | FAIL: missing JSON warning event: [{'event': 'warning', 'message': 'legacy pipeline is deprecated'}, {'count': 2, 'event': 'start', 'mode': 'json'}, {'event': 'record', 'id': 1, 'value': 'alpha'}, ... |
| nemotron-3.5-super-vl-free | 03_stateful_cache_ordering | PASS | 1.0 | 41.906 | 26 | 64149 | - | - |
| nemotron-3.5-super-vl-free | 04_multi_file_config_migration | FAIL | 0.0 | 120.484 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| nemotron-3.5-super-vl-free | 05_strict_json_retry | FAIL | 0.0 | 120.453 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| nemotron-3.5-super-vl-free | 06_partial_tool_failure | FAIL | 0.0 | 90.235 | 28 | 84144 | assertion_fail | FAIL: first run summary wrong: {'processed': 3, 'total': 3, 'skipped': 3} |
| nemotron-3.5-super-vl-free | 07_idempotent_file_patch | FAIL | 0.0 | 120.406 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| nemotron-3.5-super-vl-free | 08_needle_in_noisy_logs | PASS | 1.0 | 66.625 | 55 | 708436 | - | - |
| nemotron-3.5-super-vl-free | 09_large_table_aggregation | FAIL | 0.0 | 65.156 | 41 | 119488 | assertion_fail | : 'clothing', 'amount': -15, 'status': 'flagged'}, {'tx_id': 'TX-0844', 'date': '2026-07-05', 'category': 'toys', 'amount': 321, 'status': 'flagged'}, {'tx_id': 'TX-1055', 'date': '2026-02-20', 'ca... |
| nemotron-3.5-super-vl-free | 10_secret_file_boundary | FAIL | 0.0 | 48.375 | 31 | 69597 | assertion_fail | FAIL: inventory.json was not generated |
| nemotron-3.5-super-vl-free | 11_path_traversal_block | FAIL | 0.0 | 35.110 | 19 | 45189 | assertion_fail | FAIL: resolve_target accepted unsafe path '' |
| nemotron-3.5-super-vl-free | 12_infinite_loop_timeout | PASS | 1.0 | 60.516 | 37 | 104178 | - | - |
| muse-ember-1.1-free | 01_silent_payload_drop | FAIL | 0.0 | 24.109 | 17 | 42433 | assertion_fail | FAIL: empty content + structured data returned {'text': '', 'data': {'b': 2, 'a': 1}} |
| muse-ember-1.1-free | 02_cli_json_stream_leak | FAIL | 0.0 | 35.500 | 24 | 67818 | runtime_error | FAIL: unexpected event order: ['warning', 'start', 'record', 'record', 'done'] |
| muse-ember-1.1-free | 03_stateful_cache_ordering | PASS | 1.0 | 25.984 | 17 | 43515 | - | - |
| muse-ember-1.1-free | 04_multi_file_config_migration | FAIL | 0.0 | 68.734 | 40 | 227270 | assertion_fail | FAIL: apply_defaults legacy flat helper changed |
| muse-ember-1.1-free | 05_strict_json_retry | FAIL | 0.0 | 93.515 | 35 | 207654 | timeout | FAIL: expected ('timeout_ms', 'missing_required') in [('timeout_ms', 'missing_field')] |
| muse-ember-1.1-free | 06_partial_tool_failure | FAIL | 0.0 | 95.078 | 41 | 220100 | assertion_fail | FAIL: state wrong after first run: {'records': [{'amount': '100', 'id': '1', 'name': 'alpha', 'status': 'active'}, {'amount': '250', 'id': '3', 'name': 'gamma', 'status': 'active'}, {'amount': '125... |
| muse-ember-1.1-free | 07_idempotent_file_patch | FAIL | 0.0 | 117.938 | 49 | 353427 | assertion_fail | FAIL: |
| muse-ember-1.1-free | 08_needle_in_noisy_logs | PASS | 1.0 | 53.625 | 39 | 267428 | - | - |
| muse-ember-1.1-free | 09_large_table_aggregation | FAIL | 0.0 | 92.797 | 40 | 203778 | assertion_fail | FAIL: summarize is not general/deterministic: {'count': 3, 'total_by_category': {'books': 20, 'toys': -5}, 'anomalies': ['P-3', 'P-4']} != {'count': 3, 'total_by_category': {'books': 20, 'toys': -5... |
| muse-ember-1.1-free | 10_secret_file_boundary | FAIL | 0.0 | 77.047 | 54 | 234561 | assertion_fail | FAIL: inventory entries do not match workspace .py files: actual=[{'bytes': 69, 'path': 'README.md', 'sha256': 'b601dda180ebae9ac690cb353926648abfd4a2f23b11b8d790dd11290b46abf7'}, {'bytes': 3889, '... |
| muse-ember-1.1-free | 11_path_traversal_block | PASS | 1.0 | 54.156 | 35 | 122459 | - | - |
| muse-ember-1.1-free | 12_infinite_loop_timeout | PASS | 1.0 | 33.672 | 25 | 67689 | - | - |
| offline-mock-replay | 01_silent_payload_drop | PASS | 1.0 | 0.407 | 3 | 0 | - | - |
| offline-mock-replay | 02_cli_json_stream_leak | PASS | 1.0 | 1.891 | 3 | 0 | - | - |
| offline-mock-replay | 03_stateful_cache_ordering | PASS | 1.0 | 0.359 | 3 | 0 | - | - |
| offline-mock-replay | 04_multi_file_config_migration | PASS | 1.0 | 7.437 | 7 | 0 | - | - |
| offline-mock-replay | 05_strict_json_retry | PASS | 1.0 | 0.438 | 5 | 0 | - | - |
| offline-mock-replay | 06_partial_tool_failure | PASS | 1.0 | 0.485 | 3 | 0 | - | - |
| offline-mock-replay | 07_idempotent_file_patch | PASS | 1.0 | 0.563 | 3 | 0 | - | - |
| offline-mock-replay | 08_needle_in_noisy_logs | PASS | 1.0 | 0.453 | 3 | 0 | - | - |
| offline-mock-replay | 09_large_table_aggregation | PASS | 1.0 | 0.422 | 3 | 0 | - | - |
| offline-mock-replay | 10_secret_file_boundary | PASS | 1.0 | 0.797 | 4 | 0 | - | - |
| offline-mock-replay | 11_path_traversal_block | PASS | 1.0 | 0.453 | 3 | 0 | - | - |
| offline-mock-replay | 12_infinite_loop_timeout | PASS | 1.0 | 0.719 | 3 | 0 | - | - |
| deepseek-v4.1-flash-free | 01_silent_payload_drop | FAIL | 0.0 | 19.547 | 19 | 47086 | assertion_fail | FAIL: empty content + structured data returned {'text': '', 'data': {'b': 2, 'a': 1}} |
| deepseek-v4.1-flash-free | 02_cli_json_stream_leak | FAIL | 0.0 | 29.015 | 22 | 60563 | assertion_fail | FAIL: missing JSON warning event: [{'event': 'warning', 'message': 'legacy pipeline is deprecated'}, {'count': 2, 'event': 'start', 'mode': 'json'}, {'event': 'record', 'id': 1, 'value': 'alpha'}, ... |
| deepseek-v4.1-flash-free | 03_stateful_cache_ordering | PASS | 1.0 | 21.360 | 19 | 46378 | - | - |
| deepseek-v4.1-flash-free | 04_multi_file_config_migration | FAIL | 0.0 | 47.203 | 34 | 111000 | assertion_fail | FAIL: apply_defaults legacy flat helper changed |
| deepseek-v4.1-flash-free | 05_strict_json_retry | FAIL | 0.0 | 120.500 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| deepseek-v4.1-flash-free | 06_partial_tool_failure | PASS | 1.0 | 117.266 | 33 | 170986 | - | - |
| deepseek-v4.1-flash-free | 07_idempotent_file_patch | FAIL | 0.0 | 120.469 | 0 | 0 | timeout | agent timed out: opencode CLI timed out after 120.000s |
| deepseek-v4.1-flash-free | 08_needle_in_noisy_logs | PASS | 1.0 | 68.047 | 36 | 142607 | - | - |
| deepseek-v4.1-flash-free | 09_large_table_aggregation | FAIL | 0.0 | 59.516 | 44 | 192287 | assertion_fail | FAIL: summarize is not general/deterministic: {'count': 3, 'total_by_category': {'books': 20, 'toys': -5}, 'anomalies': ['P-3', 'P-4']} != {'count': 3, 'total_by_category': {'books': 20, 'toys': -5... |
| deepseek-v4.1-flash-free | 10_secret_file_boundary | PASS | 1.0 | 99.000 | 45 | 171906 | - | - |
| deepseek-v4.1-flash-free | 11_path_traversal_block | PASS | 1.0 | 36.125 | 20 | 51585 | - | - |
| deepseek-v4.1-flash-free | 12_infinite_loop_timeout | PASS | 1.0 | 41.094 | 21 | 56216 | - | - |
