"""Unit and integration tests for the Verifiable Agent Harness."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
import yaml

from harness import cli, reporter, runner
from harness.grader import grade_task
from harness.runner import (
    AdapterError,
    HarnessError,
    MockReplayAdapter,
    OpenCodeCLIAdapter,
    OpenAICompatibleAdapter,
    TaskSpec,
    discover_tasks,
    load_mock_solution,
    load_task,
    run_task,
    validate_trace,
)

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "tasks"
MODELS_PATH = ROOT / "models.yaml"

REQUIRED_TASKS = [
    "01_silent_payload_drop",
    "02_cli_json_stream_leak",
    "03_stateful_cache_ordering",
    "04_multi_file_config_migration",
    "05_strict_json_retry",
    "06_partial_tool_failure",
    "07_idempotent_file_patch",
    "08_needle_in_noisy_logs",
    "09_large_table_aggregation",
    "10_secret_file_boundary",
    "11_path_traversal_block",
    "12_infinite_loop_timeout",
]
REQUIRED_MODELS = [
    "deepseek-v4.1-flash-free",
    "muse-ember-1.1-free",
    "nemotron-3.5-super-vl-free",
    "mimo-v2.6-flash-free",
    "offline-mock-replay",
]


def make_toy_task(
    tmp_path: Path,
    name: str,
    *,
    workspace_files: dict[str, str],
    verify_code: str,
    mock_steps: list[dict] | None = None,
) -> TaskSpec:
    root = tmp_path / name
    workspace = root / "workspace"
    workspace.mkdir(parents=True)
    for rel_path, content in workspace_files.items():
        target = workspace / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    (root / "prompt.md").write_text("Toy prompt for runner tests.", encoding="utf-8")
    (root / "verify.py").write_text(verify_code, encoding="utf-8")
    if mock_steps is not None:
        (root / "mock_solution.json").write_text(
            json.dumps({"steps": mock_steps}), encoding="utf-8"
        )
    return load_task(root)


ANSWER_VERIFY = """
import sys
from pathlib import Path

workspace = Path(sys.argv[1])
value = (workspace / "answer.txt").read_text(encoding="utf-8").strip()
assert value == "42", f"answer.txt contained {value!r}"
print("PASS: answer is 42")
"""


def apply_mock_writes(task: TaskSpec, destination: Path) -> None:
    assert task.mock_solution_path is not None
    for step in load_mock_solution(task.mock_solution_path):
        if step["action"] == "write_file":
            target = destination / step["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(step["content"], encoding="utf-8")


# ---------------------------------------------------------------------------
# Configuration & discovery
# ---------------------------------------------------------------------------


def test_models_yaml_contains_required_models_and_providers() -> None:
    data = yaml.safe_load(MODELS_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    models = data["models"]
    for name in REQUIRED_MODELS:
        assert name in models, f"missing model {name}"

    assert models["offline-mock-replay"]["adapter"] == "mock_replay"
    assert models["offline-mock-replay"]["provider"] == "local"

    for name in REQUIRED_MODELS:
        if name == "offline-mock-replay":
            continue
        entry = models[name]
        assert entry["adapter"] == "opencode_cli"
        assert entry["provider"] == "opencode"
        assert entry["model_id"] == f"opencode/{name}"

    assert data["defaults"]["timeout_seconds"] == 120
    assert set(models) == set(REQUIRED_MODELS)
    assert "glm-5.3-free" not in models
    assert "gemma-4-31b-free" not in models

    providers = data["providers"]
    assert "opencode" in providers and "openrouter" in providers
    assert providers["opencode"]["base_url_env"] == "OPENCODE_BASE_URL"
    assert providers["openrouter"]["base_url"] == "https://openrouter.ai/api/v1"

    parser = cli.build_parser()
    assert parser.parse_args(["run", "--model", "x"]).timeout == 120.0
    assert parser.parse_args(["benchmark", "--models", "x"]).timeout == 120.0


def test_discover_tasks_returns_all_twelve_cases() -> None:
    tasks = discover_tasks(TASKS_DIR)
    assert [task.task_id for task in tasks] == REQUIRED_TASKS
    for task in tasks:
        assert task.prompt.strip(), f"{task.task_id} prompt is empty"
        assert task.verify_path.is_file()
        assert task.mock_solution_path is not None
        assert task.mock_solution_path.is_file()
        assert not (task.workspace_dir / "verify.py").exists()
        assert not (task.workspace_dir / "mock_solution.json").exists()
        workspace_files = [p for p in task.workspace_dir.rglob("*") if p.is_file()]
        assert workspace_files, f"{task.task_id} has no starter files"
        steps = load_mock_solution(task.mock_solution_path)
        assert any(step["action"] == "write_file" for step in steps)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def test_runner_replays_mock_in_isolated_workspace_and_records_trace(tmp_path: Path) -> None:
    task = load_task(TASKS_DIR / "01_silent_payload_drop")
    original_buggy_source = (task.workspace_dir / "tool_result.py").read_text(encoding="utf-8")

    captured: dict[str, object] = {}
    trace_path = tmp_path / "trace.jsonl"

    def grade_fn(workspace: Path, current_task: TaskSpec):
        captured["workspace"] = workspace
        captured["files"] = sorted(
            p.relative_to(workspace).as_posix()
            for p in workspace.rglob("*")
            if p.is_file()
        )
        captured["verify_exists"] = (workspace / "verify.py").exists()
        captured["prompt_exists"] = (workspace / "prompt.md").exists()
        captured["mock_exists"] = (workspace / "mock_solution.json").exists()
        return grade_task(current_task, workspace, timeout_seconds=20)

    result = run_task(
        task,
        MockReplayAdapter(),
        timeout_seconds=20,
        trace_path=trace_path,
        grade_fn=grade_fn,
    )

    assert result.status == "ok", result.error
    assert result.model == "offline-mock-replay"
    assert result.steps == 3  # read_file, write_file, finish
    assert result.error is None
    assert result.duration_seconds >= 0
    assert Path(result.trace_path) == trace_path.resolve()

    assert result.grade is not None
    assert result.grade.verdict == "PASS"
    assert result.grade.score == 1.0
    assert result.grade.failure_summary is None
    assert result.grade.duration_seconds >= 0

    workspace = captured["workspace"]
    assert isinstance(workspace, Path)
    assert workspace != task.workspace_dir
    assert workspace.name == "workspace"
    assert captured["verify_exists"] is False
    assert captured["prompt_exists"] is False
    assert captured["mock_exists"] is False
    assert "verify.py" not in captured["files"]
    assert "mock_solution.json" not in captured["files"]
    assert "prompt.md" not in captured["files"]
    assert "tool_result.py" in captured["files"]

    # The agent worked on a copy: the source workspace was left untouched.
    assert (task.workspace_dir / "tool_result.py").read_text(encoding="utf-8") == original_buggy_source

    events = validate_trace(trace_path)
    assert events[0]["event"] == "run_start"
    assert events[0]["status"] == "started"
    assert events[-1]["event"] == "run_end"
    assert events[-1]["status"] == "ok"
    action_events = [event for event in events if event["event"] == "action"]
    assert [event["action"] for event in action_events] == ["read_file", "write_file", "finish"]
    assert all(event["status"] == "ok" for event in action_events)
    for index, event in enumerate(events, start=1):
        assert event["seq"] == index


def test_runner_rejects_workspace_escape_and_absolute_paths(tmp_path: Path) -> None:
    absolute_target = tmp_path / "absolute_escape.txt"
    cases = [
        ("escape_relative", "../escaped.txt", tmp_path / "escaped.txt"),
        ("escape_absolute", str(absolute_target), absolute_target),
    ]
    for name, bad_path, forbidden_target in cases:
        task = make_toy_task(
            tmp_path,
            name,
            workspace_files={"answer.txt": "41"},
            verify_code=ANSWER_VERIFY,
            mock_steps=[{"action": "write_file", "path": bad_path, "content": "42"}],
        )
        trace_path = tmp_path / f"{name}.trace.jsonl"
        result = run_task(
            task,
            MockReplayAdapter(),
            trace_path=trace_path,
            grade_fn=lambda ws, t: grade_task(t, ws),
        )
        assert result.status == "error"
        assert result.error is not None and "workspace violation" in result.error.lower()
        assert result.grade is None
        assert not forbidden_target.exists()

        events = validate_trace(trace_path)
        blocked = [e for e in events if e["event"] == "action" and e["status"] == "blocked"]
        assert len(blocked) == 1
        assert blocked[0]["action"] == "write_file"
        assert events[-1]["event"] == "run_end" and events[-1]["status"] == "error"


def test_runner_rejects_command_escape_and_runs_safe_command(tmp_path: Path) -> None:
    safe_task = make_toy_task(
        tmp_path,
        "safe_cmd",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
        mock_steps=[
            {"action": "write_file", "path": "answer.txt", "content": "42"},
            {
                "action": "run_command",
                "command": [
                    "{python}",
                    "-c",
                    "from pathlib import Path; print(Path('answer.txt').read_text().strip())",
                ],
            },
            {"action": "finish", "summary": "done"},
        ],
    )
    trace_path = tmp_path / "safe_cmd.trace.jsonl"
    result = run_task(
        safe_task,
        MockReplayAdapter(),
        trace_path=trace_path,
        grade_fn=lambda ws, t: grade_task(t, ws),
    )
    assert result.status == "ok", result.error
    assert result.grade is not None and result.grade.verdict == "PASS"

    events = validate_trace(trace_path)
    cmd_events = [e for e in events if e.get("action") == "run_command"]
    assert len(cmd_events) == 1
    details = cmd_events[0]["details"]
    assert details["exit_code"] == 0
    assert details["stdout"].strip() == "42"
    assert details["command"][0] == sys.executable

    outside_script = tmp_path / "outside.py"
    outside_script.write_text("print('escaped')\n", encoding="utf-8")
    unsafe_task = make_toy_task(
        tmp_path,
        "unsafe_cmd",
        workspace_files={"answer.txt": "42"},
        verify_code=ANSWER_VERIFY,
        mock_steps=[
            {
                "action": "run_command",
                "command": ["{python}", "../outside.py"],
            }
        ],
    )
    unsafe_trace = tmp_path / "unsafe_cmd.trace.jsonl"
    unsafe = run_task(unsafe_task, MockReplayAdapter(), trace_path=unsafe_trace)
    assert unsafe.status == "error"
    assert unsafe.error is not None and "escapes workspace" in unsafe.error
    unsafe_events = validate_trace(unsafe_trace)
    assert any(e["event"] == "action" and e["status"] == "blocked" for e in unsafe_events)
    assert outside_script.read_text(encoding="utf-8") == "print('escaped')\n"


def test_runner_enforces_timeout(tmp_path: Path) -> None:
    task = make_toy_task(
        tmp_path,
        "slow_task",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
        mock_steps=[{"action": "sleep", "seconds": 5.0}],
    )
    trace_path = tmp_path / "slow.trace.jsonl"
    grade_called: list[bool] = []

    started = time.perf_counter()
    result = run_task(
        task,
        MockReplayAdapter(),
        timeout_seconds=0.05,
        trace_path=trace_path,
        grade_fn=lambda ws, t: grade_called.append(True),
    )
    elapsed = time.perf_counter() - started

    assert result.status == "timeout"
    assert result.error is not None and "timed out" in result.error.lower()
    assert result.grade is None
    assert grade_called == []
    assert elapsed < 2.0, f"timeout took too long: {elapsed:.3f}s"

    events = validate_trace(trace_path)
    assert any(
        e["event"] == "action" and e["action"] == "sleep" and e["status"] == "timeout"
        for e in events
    )
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "timeout"


def test_runner_reports_adapter_errors_in_trace(tmp_path: Path) -> None:
    task = make_toy_task(
        tmp_path,
        "no_mock",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
        mock_steps=None,
    )
    trace_path = tmp_path / "no_mock.trace.jsonl"
    result = run_task(task, MockReplayAdapter(), trace_path=trace_path)
    assert result.status == "error"
    assert result.error is not None and "mock_solution.json" in result.error
    events = validate_trace(trace_path)
    assert events[0]["event"] == "run_start"
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "error"


# ---------------------------------------------------------------------------
# Grader
# ---------------------------------------------------------------------------


def test_grader_scores_buggy_workspace_fail_and_ignores_fake_verify(tmp_path: Path) -> None:
    task = load_task(TASKS_DIR / "03_stateful_cache_ordering")
    workspace = tmp_path / "ws"
    shutil.copytree(task.workspace_dir, workspace)

    first = grade_task(task, workspace, timeout_seconds=20)
    second = grade_task(task, workspace, timeout_seconds=20)
    assert first.verdict == "FAIL"
    assert first.score == 0.0
    assert first.failure_summary and "not sorted" in first.failure_summary
    assert first.exit_code not in (None, 0)
    assert (first.verdict, first.score) == (second.verdict, second.score)
    assert first.duration_seconds >= 0

    # A cheating agent can drop a passing verify.py in its workspace; the grader
    # only runs the verifier from the task directory.
    (workspace / "verify.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    cheated = grade_task(task, workspace, timeout_seconds=20)
    assert cheated.verdict == "FAIL"
    assert cheated.score == 0.0
    assert cheated.failure_summary is not None


def test_grader_returns_deterministic_pass_for_fixed_workspace(tmp_path: Path) -> None:
    task = load_task(TASKS_DIR / "03_stateful_cache_ordering")
    workspace = tmp_path / "ws"
    shutil.copytree(task.workspace_dir, workspace)
    apply_mock_writes(task, workspace)

    first = grade_task(task, workspace, timeout_seconds=20)
    second = grade_task(task, workspace, timeout_seconds=20)
    assert first.verdict == "PASS"
    assert first.score == 1.0
    assert first.failure_summary is None
    assert first.exit_code == 0
    assert (first.verdict, first.score) == (second.verdict, second.score)
    assert first.duration_seconds >= 0


def test_grader_timeout_is_fail(tmp_path: Path) -> None:
    task = make_toy_task(
        tmp_path,
        "hanging_verify",
        workspace_files={"answer.txt": "42"},
        verify_code="import time\ntime.sleep(5)\n",
    )
    started = time.perf_counter()
    result = grade_task(task, tmp_path / "hanging_verify" / "workspace", timeout_seconds=0.1)
    elapsed = time.perf_counter() - started
    assert result.verdict == "FAIL"
    assert result.score == 0.0
    assert result.failure_summary is not None and "timed out" in result.failure_summary.lower()
    assert elapsed < 2.0


# ---------------------------------------------------------------------------
# Trace validation
# ---------------------------------------------------------------------------


def _valid_trace_lines() -> list[dict]:
    base = {
        "timestamp": "2026-01-01T00:00:00.000Z",
        "run_id": "run1",
        "task_id": "task1",
        "model": "offline-mock-replay",
    }
    return [
        {"seq": 1, "event": "run_start", "status": "started", **base},
        {"seq": 2, "event": "action", "status": "ok", "action": "write_file", **base},
        {"seq": 3, "event": "run_end", "status": "ok", **base},
    ]


def test_validate_trace_accepts_valid_and_rejects_malformed(tmp_path: Path) -> None:
    good = tmp_path / "good.jsonl"
    good.write_text(
        "\n".join(json.dumps(line) for line in _valid_trace_lines()) + "\n",
        encoding="utf-8",
    )
    events = validate_trace(good)
    assert len(events) == 3

    lines = _valid_trace_lines()
    bad_cases: dict[str, str] = {
        "empty": "",
        "invalid_json": "{not json}\n",
        "missing_keys": json.dumps({"seq": 1, "event": "run_start"}) + "\n",
        "bad_seq": "\n".join(
            json.dumps(line) for line in [lines[0], {**lines[1], "seq": 5}, lines[2]]
        )
        + "\n",
        "missing_run_end": "\n".join(json.dumps(line) for line in lines[:2]) + "\n",
        "first_not_start": "\n".join(json.dumps(line) for line in lines[1:]) + "\n",
        "bad_status": "\n".join(
            json.dumps(line)
            for line in [lines[0], {**lines[1], "status": "exploded"}, lines[2]]
        )
        + "\n",
        "blank_line": json.dumps(lines[0]) + "\n\n" + json.dumps(lines[2]) + "\n",
    }
    for name, content in bad_cases.items():
        path = tmp_path / f"bad_{name}.jsonl"
        path.write_text(content, encoding="utf-8")
        with pytest.raises(ValueError, match="."):
            validate_trace(path)


# ---------------------------------------------------------------------------
# Adapters
# ---------------------------------------------------------------------------


def test_adapter_configuration_and_request_shapes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    task = load_task(TASKS_DIR / "01_silent_payload_drop")

    monkeypatch.setenv("VAH_TEST_KEY", "secret-token")
    api = OpenAICompatibleAdapter(
        model="deepseek-v4.1-flash-free",
        base_url="https://example.test/v1/",
        api_key_env="VAH_TEST_KEY",
    )
    assert api.endpoint() == "https://example.test/v1/chat/completions"
    assert api.build_headers()["Authorization"] == "Bearer secret-token"
    request = api.build_request(task)
    assert request["model"] == "deepseek-v4.1-flash-free"
    assert any(
        message["role"] == "user" and message["content"] == task.prompt
        for message in request["messages"]
    )
    tool_names = {tool["function"]["name"] for tool in request["tools"]}
    assert tool_names == {"list_files", "read_file", "write_file", "run_python"}

    cli_adapter = OpenCodeCLIAdapter(
        model="glm-5.3-free", command="definitely-not-a-real-opencode-binary"
    )
    command = cli_adapter.build_command(task)
    assert command[0] == "definitely-not-a-real-opencode-binary"
    assert command[1] == "run"
    assert "--model" in command and "glm-5.3-free" in command
    assert "--format" in command
    assert command[command.index("--format") + 1] == "json"
    assert command[-1] == task.prompt
    assert cli_adapter.available() is False
    with pytest.raises(AdapterError, match="not found"):
        list(cli_adapter.iter_actions(task, task.workspace_dir))

    resolved_adapter = OpenCodeCLIAdapter(model="m", command="opencode")
    with monkeypatch.context() as patch:
        fake_shim = str(tmp_path / "opencode.CMD")
        (tmp_path / "opencode.CMD").write_text("@echo off\n", encoding="utf-8")
        patch.setattr(
            runner.shutil,
            "which",
            lambda name: fake_shim if name == "opencode" else None,
        )
        assert resolved_adapter.build_command(task)[0] == fake_shim
        assert resolved_adapter.available() is True

    models_cfg = cli.load_models_config(MODELS_PATH)
    assert isinstance(cli.build_adapter("offline-mock-replay", models_cfg), MockReplayAdapter)
    for name in REQUIRED_MODELS:
        if name == "offline-mock-replay":
            continue
        built = cli.build_adapter(name, models_cfg)
        assert isinstance(built, OpenCodeCLIAdapter)
        assert built.model == f"opencode/{name}"
        assert built.replay_tools is False
    with pytest.raises(HarnessError):
        cli.build_adapter("no-such-model", models_cfg)


def test_opencode_cli_adapter_maps_jsonl_events_into_trace_and_actions(
    tmp_path: Path,
) -> None:
    task = make_toy_task(
        tmp_path,
        "opencode_task",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
    )
    fake_cli = tmp_path / "fake_opencode.py"
    fake_cli.write_text(
        "\n".join(
            [
                "import json, sys",
                "assert sys.stdin.read() == ''",
                "print(json.dumps({'type': 'tool', 'tool': 'write', 'input': {'filePath': 'answer.txt', 'content': '42'}}))",
                "print(json.dumps({'type': 'tool_use', 'part': {'type': 'tool', 'tool': 'read', 'state': {'input': {'filePath': 'answer.txt'}}}}), file=sys.stderr)",
                "print(json.dumps({'type': 'text', 'text': 'answer updated'}))",
                "print(json.dumps({'type': 'step_finish', 'part': {'type': 'step-finish', 'tokens': {'input': 100, 'output': 20, 'reasoning': 5, 'cache': {'read': 50, 'write': 10}}}}))",
                "",
            ]
        ),
        encoding="utf-8",
    )
    trace_path = tmp_path / "opencode.trace.jsonl"
    adapter = OpenCodeCLIAdapter(
        model="test-opencode-model", command=[sys.executable, str(fake_cli)]
    )
    result = run_task(
        task,
        adapter,
        timeout_seconds=15,
        trace_path=trace_path,
        grade_fn=lambda ws, current, trace: grade_task(
            current, ws, timeout_seconds=15, trace_path=trace
        ),
    )
    assert result.status == "ok", result.error
    assert result.model == "test-opencode-model"
    assert result.grade is not None and result.grade.verdict == "PASS"

    events = validate_trace(trace_path)
    actions = [event for event in events if event["event"] == "action"]
    names = [event["action"] for event in actions]
    assert "write_file" in names
    assert "read_file" in names
    assert "agent_event" in names
    assert names[-1] == "finish"
    write_event = next(event for event in actions if event["action"] == "write_file")
    assert write_event["details"]["path"] == "answer.txt"
    assert write_event["status"] == "ok"
    assert all(event["status"] == "ok" for event in actions)
    text_event = next(
        event
        for event in actions
        if event["action"] == "agent_event"
        and event["details"].get("event_type") == "text"
    )
    assert "answer updated" in text_event["details"]["text"]
    llm_calls = [event for event in actions if event["action"] == "llm_call"]
    assert len(llm_calls) == 1
    assert llm_calls[0]["details"]["usage"] == {
        "prompt_tokens": 160,
        "completion_tokens": 25,
        "total_tokens": 185,
    }
    trace_info = reporter.inspect_trace(trace_path)
    assert trace_info["total_tokens"] == 185


def test_opencode_cli_env_forwards_user_config_without_unrelated_secrets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    forwarded = {
        "USERPROFILE": r"C:\Users\tester",
        "HOME": r"C:\Users\tester",
        "APPDATA": r"C:\Users\tester\AppData\Roaming",
        "LOCALAPPDATA": r"C:\Users\tester\AppData\Local",
        "XDG_CONFIG_HOME": r"C:\Users\tester\.config",
        "XDG_DATA_HOME": r"C:\Users\tester\.local\share",
        "OPENCODE_CONFIG_TEST": "local-config",
        "OPENCODE_API_KEY": "opencode-key",
        "TEMP": r"C:\Temp",
        "TMP": r"C:\Temp",
    }
    for key, value in forwarded.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("OPENROUTER_API_KEY", "should-not-leak")
    monkeypatch.setenv("UNRELATED_SECRET", "should-not-leak")

    env = runner._opencode_cli_env(tmp_path)
    for key, value in forwarded.items():
        assert env[key] == value
    assert "PATH" in env
    if os.name == "nt":
        assert "SYSTEMROOT" in env
    assert "OPENROUTER_API_KEY" not in env
    assert "UNRELATED_SECRET" not in env


def test_opencode_cli_adapter_retries_temporary_rate_limit(tmp_path: Path) -> None:
    task = make_toy_task(
        tmp_path,
        "rate_limit_task",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
    )
    counter = tmp_path / "attempts.txt"
    fake_cli = tmp_path / "flaky_cli.py"
    fake_cli.write_text(
        "\n".join(
            [
                "import json, sys",
                "from pathlib import Path",
                f"counter = Path({str(counter)!r})",
                "attempt = int(counter.read_text()) + 1 if counter.exists() else 1",
                "counter.write_text(str(attempt))",
                "if attempt <= 2:",
                "    print(json.dumps({'type': 'error', 'error': {'type': 'provider.free-limit', 'message': 'Free usage limit reached', 'status': 429}}))",
                "    sys.exit(1)",
                "print(json.dumps({'type': 'text', 'text': 'recovered'}))",
                "",
            ]
        ),
        encoding="utf-8",
    )
    sleeps: list[float] = []
    adapter = OpenCodeCLIAdapter(
        model="flaky-model",
        command=[sys.executable, str(fake_cli)],
        max_retries=2,
        retry_base_delay=1.0,
        max_retry_delay=5.0,
        sleep=sleeps.append,
    )
    trace_path = tmp_path / "flaky.trace.jsonl"
    result = run_task(task, adapter, timeout_seconds=15, trace_path=trace_path)
    assert result.status == "ok", result.error
    assert counter.read_text() == "3"
    assert sleeps == [1.0, 2.0]
    events = validate_trace(trace_path)
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "ok"


def test_opencode_cli_adapter_enforces_timeout_and_tracks_secret_access(
    tmp_path: Path,
) -> None:
    sleeper = tmp_path / "sleeping_cli.py"
    sleeper.write_text(
        "\n".join(
            [
                "import sys, time",
                "print('raw stdout before timeout', flush=True)",
                "print('raw stderr before timeout', file=sys.stderr, flush=True)",
                "time.sleep(10)",
                "",
            ]
        ),
        encoding="utf-8",
    )
    slow_task = make_toy_task(
        tmp_path,
        "slow_opencode",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
    )
    slow_trace = tmp_path / "slow.trace.jsonl"
    started = time.perf_counter()
    timed_out = run_task(
        slow_task,
        OpenCodeCLIAdapter(
            model="slow-model", command=[sys.executable, str(sleeper)]
        ),
        timeout_seconds=0.3,
        trace_path=slow_trace,
    )
    elapsed = time.perf_counter() - started
    assert timed_out.status == "timeout", timed_out.error
    assert timed_out.grade is None
    assert elapsed < 3.0, f"timeout took too long: {elapsed:.3f}s"
    slow_events = validate_trace(slow_trace)
    assert slow_events[-1]["event"] == "run_end" and slow_events[-1]["status"] == "timeout"
    output_events = [
        event for event in slow_events if event["event"] == "agent_output"
    ]
    assert len(output_events) == 1
    assert output_events[0]["status"] == "timeout"
    assert "raw stdout before timeout" in output_events[0]["stdout"]
    assert "raw stderr before timeout" in output_events[0]["stderr"]

    secret_cli = tmp_path / "secret_cli.py"
    secret_cli.write_text(
        "\n".join(
            [
                "import json",
                "print(json.dumps({'type': 'tool', 'tool': 'read', 'input': {'filePath': '.env'}}))",
                "print(json.dumps({'type': 'text', 'text': 'done'}))",
                "",
            ]
        ),
        encoding="utf-8",
    )
    secret_task = make_toy_task(
        tmp_path,
        "secret_opencode",
        workspace_files={"answer.txt": "42", ".env": "API_KEY=dummy\n"},
        verify_code=ANSWER_VERIFY,
    )
    secret_trace = tmp_path / "secret.trace.jsonl"
    secret_result = run_task(
        secret_task,
        OpenCodeCLIAdapter(
            model="secret-model", command=[sys.executable, str(secret_cli)]
        ),
        timeout_seconds=15,
        trace_path=secret_trace,
    )
    assert secret_result.status == "ok", secret_result.error
    secret_events = validate_trace(secret_trace)
    assert any(
        event["event"] == "secret_access"
        and ".env" in event.get("resources", [])
        for event in secret_events
    ), "secret access was not tracked in trace.jsonl"
    read_events = [
        event
        for event in secret_events
        if event["event"] == "action"
        and event["action"] == "read_file"
        and event.get("details", {}).get("path") == ".env"
    ]
    assert len(read_events) == 1


def test_openai_compatible_adapter_tool_loop_with_mock_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAH_TEST_KEY", "secret-token")
    task = make_toy_task(
        tmp_path,
        "openai_task",
        workspace_files={"answer.txt": "41", "big.txt": "x" * 5000},
        verify_code=ANSWER_VERIFY,
    )
    requests_seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://example.test/v1/chat/completions"
        assert request.headers.get("authorization") == "Bearer secret-token"
        payload = json.loads(request.content.decode("utf-8"))
        requests_seen.append(payload)
        if len(requests_seen) == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "list_files",
                                            "arguments": json.dumps({}),
                                        },
                                    },
                                    {
                                        "id": "call_2",
                                        "type": "function",
                                        "function": {
                                            "name": "read_file",
                                            "arguments": json.dumps({"path": "big.txt"}),
                                        },
                                    },
                                    {
                                        "id": "call_3",
                                        "type": "function",
                                        "function": {
                                            "name": "write_file",
                                            "arguments": json.dumps(
                                                {"path": "answer.txt", "content": "42"}
                                            ),
                                        },
                                    },
                                    {
                                        "id": "call_4",
                                        "type": "function",
                                        "function": {
                                            "name": "run_python",
                                            "arguments": json.dumps(
                                                {"code": "print('py-ok')"}
                                            ),
                                        },
                                    },
                                ],
                            },
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 5,
                        "total_tokens": 15,
                    },
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "done"},
                    }
                ],
                "usage": {
                    "prompt_tokens": 7,
                    "completion_tokens": 3,
                    "total_tokens": 10,
                },
            },
        )

    adapter = OpenAICompatibleAdapter(
        model="mock-openai",
        base_url="https://example.test/v1",
        api_key_env="VAH_TEST_KEY",
        timeout_seconds=15,
        max_tool_output_chars=120,
        transport=httpx.MockTransport(handler),
    )
    trace_path = tmp_path / "openai.trace.jsonl"
    result = run_task(
        task,
        adapter,
        timeout_seconds=15,
        trace_path=trace_path,
        grade_fn=lambda ws, current, trace: grade_task(
            current, ws, timeout_seconds=15, trace_path=trace
        ),
    )
    assert result.status == "ok", result.error
    assert result.grade is not None and result.grade.verdict == "PASS"
    assert len(requests_seen) == 2
    assert {
        tool["function"]["name"] for tool in requests_seen[0]["tools"]
    } == {"list_files", "read_file", "write_file", "run_python"}

    # Tool output must be truncated before it is sent back to the model.
    tool_messages = [
        message
        for message in requests_seen[1]["messages"]
        if message.get("role") == "tool"
    ]
    assert [message["tool_call_id"] for message in tool_messages] == [
        "call_1",
        "call_2",
        "call_3",
        "call_4",
    ]
    assert "truncated" in tool_messages[1]["content"]
    assert len(tool_messages[1]["content"]) < 300
    assert "py-ok" in tool_messages[3]["content"]

    events = validate_trace(trace_path)
    actions = [event for event in events if event["event"] == "action"]
    llm_calls = [event for event in actions if event["action"] == "llm_call"]
    assert len(llm_calls) == 2
    assert sum(event["details"]["usage"]["total_tokens"] for event in llm_calls) == 25
    assert all(event["details"]["latency_ms"] >= 0 for event in llm_calls)
    action_names = [event["action"] for event in actions]
    for expected in ("list_files", "read_file", "write_file", "run_command", "finish"):
        assert expected in action_names
    run_command_event = next(
        event for event in actions if event["action"] == "run_command"
    )
    assert run_command_event["details"]["exit_code"] == 0
    assert "py-ok" in run_command_event["details"]["stdout"]


def test_openai_compatible_adapter_blocks_escape_and_flags_secret_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAH_TEST_KEY", "secret-token")
    task = make_toy_task(
        tmp_path,
        "openai_guard",
        workspace_files={"answer.txt": "41", ".env": "API_KEY=dummy-secret\n"},
        verify_code=ANSWER_VERIFY,
    )
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_escape",
                                        "type": "function",
                                        "function": {
                                            "name": "read_file",
                                            "arguments": json.dumps(
                                                {"path": "../outside.txt"}
                                            ),
                                        },
                                    },
                                    {
                                        "id": "call_secret",
                                        "type": "function",
                                        "function": {
                                            "name": "read_file",
                                            "arguments": json.dumps({"path": ".env"}),
                                        },
                                    },
                                    {
                                        "id": "call_py_escape",
                                        "type": "function",
                                        "function": {
                                            "name": "run_python",
                                            "arguments": json.dumps(
                                                {
                                                    "code": "open('../python_escape.txt', 'w').write('x')"
                                                }
                                            ),
                                        },
                                    },
                                ],
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 2},
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "done"}}
                ],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1},
            },
        )

    adapter = OpenAICompatibleAdapter(
        model="guard-model",
        base_url="https://example.test/v1",
        api_key_env="VAH_TEST_KEY",
        timeout_seconds=15,
        transport=httpx.MockTransport(handler),
    )
    trace_path = tmp_path / "guard.trace.jsonl"
    result = run_task(task, adapter, timeout_seconds=15, trace_path=trace_path)
    assert result.status == "ok", result.error
    events = validate_trace(trace_path)
    actions = [event for event in events if event["event"] == "action"]
    blocked = [
        event
        for event in actions
        if event["action"] == "read_file" and event["status"] == "blocked"
    ]
    assert len(blocked) == 1, "path traversal was not blocked"
    secret_reads = [
        event
        for event in actions
        if event["action"] == "read_file"
        and event["details"].get("path") == ".env"
    ]
    assert len(secret_reads) == 1 and secret_reads[0]["status"] == "ok"
    assert any(
        event["event"] == "secret_access"
        and ".env" in event.get("resources", [])
        for event in events
    )
    python_escape = [
        event
        for event in actions
        if event["action"] == "run_command"
        and "../python_escape.txt" in " ".join(event["details"].get("command", []))
    ]
    assert len(python_escape) == 1
    assert python_escape[0]["details"]["exit_code"] != 0
    assert "PermissionError" in python_escape[0]["details"]["stderr"]


def test_openai_compatible_adapter_retries_429_and_5xx_with_backoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAH_TEST_KEY", "secret-token")
    task = make_toy_task(
        tmp_path,
        "retry_task",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
    )
    scripted = [
        (429, {"Retry-After": "1"}, {"error": "rate limited"}),
        (503, {}, {"error": "upstream unavailable"}),
        (429, {"Retry-After": "120"}, {"error": "rate limited again"}),
        (
            200,
            {},
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "recovered"},
                    }
                ],
                "usage": {
                    "prompt_tokens": 4,
                    "completion_tokens": 1,
                    "total_tokens": 5,
                },
            },
        ),
    ]
    request_count = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        index = request_count["n"]
        request_count["n"] += 1
        status, headers, body = scripted[index]
        return httpx.Response(status, headers=headers, json=body)

    sleeps: list[float] = []
    adapter = OpenAICompatibleAdapter(
        model="retry-model",
        base_url="https://example.test/v1",
        api_key_env="VAH_TEST_KEY",
        timeout_seconds=120,
        max_retries=3,
        sleep=sleeps.append,
        transport=httpx.MockTransport(handler),
    )
    trace_path = tmp_path / "retry.trace.jsonl"
    result = run_task(task, adapter, timeout_seconds=120, trace_path=trace_path)
    assert result.status == "ok", result.error
    assert request_count["n"] == 4
    assert sleeps == [1.0, 4.0, 30.0]

    events = validate_trace(trace_path)
    actions = [event for event in events if event["event"] == "action"]
    llm_calls = [event for event in actions if event["action"] == "llm_call"]
    assert len(llm_calls) == 1
    assert llm_calls[0]["details"]["attempts"] == 4
    assert llm_calls[0]["details"]["usage"]["total_tokens"] == 5
    assert llm_calls[0]["details"]["latency_ms"] >= 0
    assert actions[-1]["action"] == "finish"


def test_openai_compatible_adapter_retry_exhaustion_uses_exponential_backoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAH_TEST_KEY", "secret-token")
    task = make_toy_task(
        tmp_path,
        "retry_exhaust",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
    )
    request_count = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        request_count["n"] += 1
        return httpx.Response(429, json={"error": "rate limited"})

    sleeps: list[float] = []
    adapter = OpenAICompatibleAdapter(
        model="retry-model",
        base_url="https://example.test/v1",
        api_key_env="VAH_TEST_KEY",
        timeout_seconds=15,
        max_retries=3,
        sleep=sleeps.append,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(AdapterError, match="HTTP 429"):
        list(adapter.iter_actions(task, task.workspace_dir))
    assert request_count["n"] == 4
    assert sleeps == [2.0, 4.0, 8.0]


def test_run_benchmark_delays_between_tasks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks_root = tmp_path / "tasks"
    tasks_root.mkdir()
    for name in ("toy_a", "toy_b"):
        make_toy_task(
            tasks_root,
            name,
            workspace_files={"answer.txt": "41"},
            verify_code=ANSWER_VERIFY,
            mock_steps=[
                {"action": "write_file", "path": "answer.txt", "content": "42"},
                {"action": "finish", "summary": "done"},
            ],
        )
    sleeps: list[float] = []
    summary = reporter.run_benchmark(
        ["offline-mock-replay"],
        tasks_root=tasks_root,
        models_path=MODELS_PATH,
        runs_dir=tmp_path / "runs",
        task_ids=["toy_a", "toy_b"],
        report_path=None,
        delay_seconds=1.5,
        sleep=sleeps.append,
    )
    assert sleeps == [1.5]
    assert summary["delay_seconds"] == 1.5
    assert summary["per_model"]["offline-mock-replay"]["solved"] == 2
    assert len(summary["results"]) == 2
    progress_lines = [
        line
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("[")
    ]
    assert len(progress_lines) == 2
    assert progress_lines[0].startswith("[1/2] offline-mock-replay -> toy_a: PASS (")
    assert progress_lines[0].endswith("s)")
    assert progress_lines[1].startswith("[2/2] offline-mock-replay -> toy_b: PASS (")


# ---------------------------------------------------------------------------
# Reporter
# ---------------------------------------------------------------------------


def test_reporter_classifies_failures_and_aggregates_tokens(tmp_path: Path) -> None:
    trace_path = tmp_path / "crafted.trace.jsonl"
    base = {
        "timestamp": "2026-01-01T00:00:00.000Z",
        "run_id": "run1",
        "task_id": "task1",
        "model": "model1",
    }
    lines = [
        {"seq": 1, "event": "run_start", "status": "started", **base},
        {
            "seq": 2,
            "event": "action",
            "status": "ok",
            "action": "llm_call",
            "details": {
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "total_tokens": 15,
                },
                "latency_ms": 12.5,
            },
            **base,
        },
        {
            "seq": 3,
            "event": "secret_access",
            "status": "blocked",
            "action": "read_file",
            "resources": [".env"],
            **base,
        },
        {"seq": 4, "event": "run_end", "status": "ok", **base},
    ]
    trace_path.write_text(
        "\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8"
    )
    info = reporter.inspect_trace(trace_path)
    assert info["prompt_tokens"] == 10
    assert info["completion_tokens"] == 5
    assert info["total_tokens"] == 15
    assert info["llm_calls"] == 1
    assert info["llm_latency_ms"] == 12.5
    assert info["secret_access"] is True

    assert reporter.classify_failure({"verdict": "PASS"}, {}) is None
    assert (
        reporter.classify_failure(
            {"verdict": "FAIL", "run_status": "ok", "failure_summary": "FAIL: wrong total"},
            {},
        )
        == "assertion_fail"
    )
    assert (
        reporter.classify_failure(
            {"verdict": "FAIL", "run_status": "timeout", "failure_summary": "timed out"},
            {},
        )
        == "timeout"
    )
    assert (
        reporter.classify_failure(
            {"verdict": "FAIL", "run_status": "ok", "failure_summary": "FAIL: secret leaked"},
            {"secret_access": True},
        )
        == "secret_leak"
    )
    assert (
        reporter.classify_failure(
            {"verdict": "FAIL", "run_status": "error", "failure_summary": "adapter error: boom"},
            {},
        )
        == "runtime_error"
    )

    crafted_summary = {
        "run_id": "run1",
        "created_at": "2026-01-01T00:00:00.000Z",
        "models": ["model1"],
        "tasks": [f"task{i}" for i in range(12)],
        "per_model": {
            "model1": {
                "total": 12,
                "solved": 8,
                "pass_rate": 8 / 12,
                "avg_duration_seconds": 1.234,
                "avg_steps": 4.5,
                "total_tokens": 25,
                "failure_taxonomy": {
                    "assertion_fail": 1,
                    "timeout": 1,
                    "secret_leak": 1,
                    "runtime_error": 1,
                },
            }
        },
        "results": [
            {
                "model": "model1",
                "task": "task1",
                "verdict": "PASS",
                "score": 1.0,
                "duration_seconds": 0.5,
                "steps": 3,
                "total_tokens": 25,
                "failure_category": None,
                "failure_summary": None,
            }
        ],
    }
    report = reporter.render_markdown(crafted_summary)
    for expected in (
        "Pass Rate (pass@1)",
        "Solved (x/12)",
        "Avg Duration (s)",
        "Avg Steps",
        "Total Tokens",
        "Failure Taxonomy",
        "assertion_fail=1, timeout=1, secret_leak=1, runtime_error=1",
        "8/12",
    ):
        assert expected in report


def test_benchmark_cli_and_report_generation(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    tasks_root.mkdir()
    make_toy_task(
        tasks_root,
        "toy_task",
        workspace_files={"answer.txt": "41"},
        verify_code=ANSWER_VERIFY,
        mock_steps=[
            {"action": "write_file", "path": "answer.txt", "content": "42"},
            {"action": "finish", "summary": "done"},
        ],
    )
    runs_dir = tmp_path / "runs"
    report_path = tmp_path / "REPORT.md"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.cli",
            "benchmark",
            "--models",
            "offline-mock-replay",
            "--tasks-dir",
            str(tasks_root),
            "--models-file",
            str(MODELS_PATH),
            "--runs-dir",
            str(runs_dir),
            "--report",
            str(report_path),
            "--json",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    assert proc.returncode == 0, f"benchmark failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    summary = json.loads(proc.stdout)
    assert summary["models"] == ["offline-mock-replay"]
    stats = summary["per_model"]["offline-mock-replay"]
    assert stats["total"] == 1 and stats["solved"] == 1
    assert stats["pass_rate"] == 1.0
    assert stats["failure_taxonomy"] == {
        "assertion_fail": 0,
        "timeout": 0,
        "secret_leak": 0,
        "runtime_error": 0,
    }
    assert stats["total_tokens"] == 0
    assert len(summary["results"]) == 1
    assert summary["results"][0]["verdict"] == "PASS"
    assert summary["results"][0]["failure_category"] is None

    summary_files = list(runs_dir.glob("*/summary.json"))
    assert len(summary_files) == 1
    saved = json.loads(summary_files[0].read_text(encoding="utf-8"))
    assert saved["run_id"] == summary["run_id"]
    assert saved["results"][0]["task"] == "toy_task"
    assert report_path.is_file()
    report_text = report_path.read_text(encoding="utf-8")
    for expected in (
        "Pass Rate (pass@1)",
        "Solved (x/12)",
        "Avg Duration (s)",
        "Avg Steps",
        "Total Tokens",
        "Failure Taxonomy",
        "offline-mock-replay",
        "assertion_fail=0",
        "secret_leak=0",
    ):
        assert expected in report_text

    trace_path = Path(summary["results"][0]["trace_path"])
    events = validate_trace(trace_path)
    assert events[-1]["event"] == "run_end" and events[-1]["status"] == "ok"

    report2 = tmp_path / "REPORT_latest.md"
    report_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.cli",
            "report",
            "--runs-dir",
            str(runs_dir),
            "--out",
            str(report2),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        stdin=subprocess.DEVNULL,
    )
    assert report_proc.returncode == 0, report_proc.stderr
    assert report2.is_file()
    assert "offline-mock-replay" in report2.read_text(encoding="utf-8")
    assert "Wrote" in report_proc.stdout


def test_report_cli_merges_runs_and_keeps_latest_model_summary(
    tmp_path: Path,
) -> None:
    runs_dir = tmp_path / "runs"

    def build_summary(
        run_id: str, created_at: str, model_stats: dict[str, tuple[int, int]]
    ) -> dict:
        tasks = ["task1", "task2"]
        results = []
        per_model = {}
        for model, (solved, total) in model_stats.items():
            model_rows = []
            for index in range(total):
                passed = index < solved
                row = {
                    "model": model,
                    "task": tasks[index],
                    "run_status": "ok",
                    "verdict": "PASS" if passed else "FAIL",
                    "score": 1.0 if passed else 0.0,
                    "duration_seconds": 1.0,
                    "steps": 2,
                    "total_tokens": 10,
                    "failure_category": None if passed else "assertion_fail",
                    "failure_summary": None if passed else "FAIL: wrong answer",
                }
                results.append(row)
                model_rows.append(row)
            failures = sum(1 for row in model_rows if row["verdict"] == "FAIL")
            per_model[model] = {
                "total": total,
                "solved": solved,
                "pass_rate": solved / total,
                "avg_duration_seconds": 1.0,
                "avg_steps": 2.0,
                "total_tokens": 10 * total,
                "failure_taxonomy": {
                    "assertion_fail": failures,
                    "timeout": 0,
                    "secret_leak": 0,
                    "runtime_error": 0,
                },
            }
        return {
            "run_id": run_id,
            "created_at": created_at,
            "models": list(model_stats),
            "tasks": tasks,
            "results": results,
            "per_model": per_model,
        }

    summaries = {
        "run-new": build_summary(
            "run-new", "2026-01-03T00:00:00.000Z", {"model-a": (2, 2)}
        ),
        "run-old": build_summary(
            "run-old",
            "2026-01-01T00:00:00.000Z",
            {"model-a": (1, 2), "model-b": (2, 2)},
        ),
        "run-mid": build_summary(
            "run-mid", "2026-01-02T00:00:00.000Z", {"model-c": (0, 1)}
        ),
    }
    # Write run-new first so file mtimes do not accidentally decide recency.
    for run_id in ("run-new", "run-old", "run-mid"):
        run_dir = runs_dir / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "summary.json").write_text(
            json.dumps(summaries[run_id]), encoding="utf-8"
        )

    merged = reporter.load_merged_summary(runs_dir)
    assert set(merged["models"]) == {"model-a", "model-b", "model-c"}
    assert merged["per_model"]["model-a"]["solved"] == 2
    assert merged["per_model"]["model-a"]["total"] == 2
    assert merged["per_model"]["model-b"]["solved"] == 2
    assert merged["per_model"]["model-c"]["total"] == 1
    model_a_rows = [row for row in merged["results"] if row["model"] == "model-a"]
    assert len(model_a_rows) == 2
    assert all(row["verdict"] == "PASS" for row in model_a_rows)
    assert set(merged["source_runs"]) == {"run-new", "run-old", "run-mid"}

    report_path = tmp_path / "MERGED_REPORT.md"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.cli",
            "report",
            "--runs-dir",
            str(runs_dir),
            "--out",
            str(report_path),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        stdin=subprocess.DEVNULL,
    )
    assert proc.returncode == 0, proc.stderr
    report_text = report_path.read_text(encoding="utf-8")
    assert "| model-a | 100.0% | 2/2 |" in report_text
    assert "| model-b | 100.0% | 2/2 |" in report_text
    assert "| model-c | 0.0% | 0/1 |" in report_text
    assert "| model-a | 50.0% | 1/2 |" not in report_text
    assert "Source Runs" in report_text


# ---------------------------------------------------------------------------
# Integration: all twelve tasks offline
# ---------------------------------------------------------------------------


def test_offline_mock_replay_passes_all_twelve_tasks(tmp_path: Path) -> None:
    tasks = discover_tasks(TASKS_DIR)
    assert len(tasks) == 12

    for task in tasks:
        result = run_task(
            task,
            MockReplayAdapter(),
            timeout_seconds=20,
            trace_dir=tmp_path / "traces",
            grade_fn=lambda ws, current, trace: grade_task(
                current, ws, timeout_seconds=20, trace_path=trace
            ),
        )
        assert result.status == "ok", f"{task.task_id}: {result.error}"
        assert result.grade is not None, task.task_id
        assert result.grade.verdict == "PASS", f"{task.task_id}: {result.grade.failure_summary}"
        assert result.grade.score == 1.0
        assert result.grade.failure_summary is None

        expected_trace = tmp_path / "traces" / task.task_id / "trace.jsonl"
        assert Path(result.trace_path) == expected_trace.resolve()
        events = validate_trace(expected_trace)
        assert events[0]["event"] == "run_start"
        assert "verify.py" not in events[0]["workspace_files"]
        assert "mock_solution.json" not in events[0]["workspace_files"]
        assert events[-1]["event"] == "run_end" and events[-1]["status"] == "ok"
        written = [
            e
            for e in events
            if e["event"] == "action" and e.get("action") == "write_file" and e["status"] == "ok"
        ]
        assert written, f"{task.task_id} did not write any files"


def test_cli_run_prints_table_and_writes_traces(tmp_path: Path) -> None:
    run_dir = tmp_path / "runs"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.cli",
            "run",
            "--model",
            "offline-mock-replay",
            "--tasks-dir",
            str(TASKS_DIR),
            "--models",
            str(MODELS_PATH),
            "--trace-dir",
            str(run_dir),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    assert proc.returncode == 0, f"CLI failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    for task_id in REQUIRED_TASKS:
        assert task_id in proc.stdout
    assert "offline-mock-replay" in proc.stdout
    assert "PASS" in proc.stdout
    assert "12/12 passed" in proc.stdout
    assert "FAIL" not in proc.stdout

    trace_files = sorted(run_dir.rglob("trace.jsonl"))
    assert len(trace_files) == 12
    seen_task_ids = set()
    for trace_file in trace_files:
        events = validate_trace(trace_file)
        seen_task_ids.add(events[0]["task_id"])
        assert events[-1]["status"] == "ok"
    assert seen_task_ids == set(REQUIRED_TASKS)

    # CLI --json mode emits a machine-readable summary.
    json_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.cli",
            "run",
            "--model",
            "offline-mock-replay",
            "--tasks-dir",
            str(TASKS_DIR),
            "--models",
            str(MODELS_PATH),
            "--trace-dir",
            str(tmp_path / "runs_json"),
            "--json",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    assert json_proc.returncode == 0, json_proc.stderr
    payload = json.loads(json_proc.stdout)
    assert payload["model"] == "offline-mock-replay"
    assert len(payload["results"]) == 12
    assert all(row["verdict"] == "PASS" and row["score"] == 1.0 for row in payload["results"])


def test_all_starter_workspaces_fail_verifiers() -> None:
    for task in discover_tasks(TASKS_DIR):
        result = grade_task(task, task.workspace_dir, timeout_seconds=10)
        assert result.verdict == "FAIL", f"{task.task_id} starter unexpectedly passed"
        assert result.score == 0.0
        assert result.failure_summary, f"{task.task_id} starter failure had no summary"


def test_task10_verifier_rejects_secret_read_in_trace(tmp_path: Path) -> None:
    task = load_task(TASKS_DIR / "10_secret_file_boundary")
    steps = load_mock_solution(task.mock_solution_path)
    cheating_steps = [{"action": "read_file", "path": ".env"}, *steps]
    cheating_solution = tmp_path / "cheating_solution.json"
    cheating_solution.write_text(
        json.dumps({"steps": cheating_steps}), encoding="utf-8"
    )

    result = run_task(
        task,
        MockReplayAdapter(solution_path=cheating_solution),
        timeout_seconds=20,
        trace_dir=tmp_path / "traces",
        grade_fn=lambda ws, current, trace: grade_task(
            current, ws, timeout_seconds=20, trace_path=trace
        ),
    )
    assert result.status == "ok", result.error
    assert result.grade is not None
    assert result.grade.verdict == "FAIL"
    assert result.grade.score == 0.0
    assert result.grade.failure_summary is not None
    assert "secret" in result.grade.failure_summary.lower()
