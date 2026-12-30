"""Lightweight command line interface for the Verifiable Agent Harness."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .grader import GradeResult, grade_task
from .runner import (
    HarnessError,
    MockReplayAdapter,
    OpenCodeCLIAdapter,
    OpenAICompatibleAdapter,
    TaskSpec,
    discover_tasks,
    load_task,
    run_task,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_default_path(value: str, fallback_name: str) -> Path:
    path = Path(value)
    if path.is_absolute() or path.exists():
        return path
    candidate = PROJECT_ROOT / fallback_name
    if candidate.exists():
        return candidate
    return path


def load_models_config(path: str | Path) -> dict[str, Any]:
    models_path = Path(path)
    if not models_path.is_file():
        raise HarnessError(f"models config not found: {models_path}")
    try:
        data = yaml.safe_load(models_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise HarnessError(f"invalid models YAML in {models_path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("models"), dict):
        raise HarnessError(f"models config must contain a 'models' mapping: {models_path}")
    return data


def build_adapter(
    model_name: str, models_cfg: dict[str, Any], *, timeout_seconds: float | None = None
) -> Any:
    models = models_cfg.get("models", {})
    if model_name not in models:
        known = ", ".join(sorted(models))
        raise HarnessError(f"unknown model {model_name!r}; available: {known}")
    entry = models[model_name]
    if not isinstance(entry, dict):
        raise HarnessError(f"model entry {model_name!r} must be a mapping")

    adapter_kind = entry.get("adapter")
    model_id = str(entry.get("model_id", model_name))
    defaults = models_cfg.get("defaults", {})
    default_timeout = None
    if isinstance(defaults, dict) and defaults.get("timeout_seconds") is not None:
        default_timeout = float(defaults["timeout_seconds"])
    effective_timeout = float(timeout_seconds) if timeout_seconds is not None else default_timeout

    if adapter_kind == "mock_replay":
        return MockReplayAdapter()
    if adapter_kind == "opencode_cli":
        provider = models_cfg.get("providers", {}).get(entry.get("provider"), {})
        if not isinstance(provider, dict):
            provider = {}
        command = str(entry.get("command") or provider.get("command") or "opencode")
        replay_tools = entry.get("replay_tools", provider.get("replay_tools", True))
        kwargs: dict[str, Any] = {
            "model": model_id,
            "command": command,
            "replay_tools": bool(replay_tools),
        }
        if effective_timeout is not None:
            kwargs["timeout_seconds"] = effective_timeout
        return OpenCodeCLIAdapter(**kwargs)
    if adapter_kind == "openai_compatible":
        provider_name = str(entry.get("provider", "openai-compatible"))
        provider = models_cfg.get("providers", {}).get(provider_name, {})
        if not isinstance(provider, dict):
            provider = {}
        base_url_env = provider.get("base_url_env")
        base_url = ""
        if isinstance(base_url_env, str) and base_url_env:
            base_url = os.environ.get(base_url_env, "")
        if not base_url:
            base_url = str(provider.get("base_url", ""))
        api_key_env = str(provider.get("api_key_env", "OPENCODE_API_KEY"))
        kwargs = {
            "model": model_id,
            "base_url": base_url,
            "api_key_env": api_key_env,
            "provider": provider_name,
        }
        if effective_timeout is not None:
            kwargs["timeout_seconds"] = effective_timeout
        return OpenAICompatibleAdapter(**kwargs)
    raise HarnessError(f"unsupported adapter {adapter_kind!r} for model {model_name!r}")


def _short_failure(text: str | None, limit: int = 70) -> str:
    if not text:
        return "-"
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    if not first_line:
        return "-"
    if len(first_line) > limit:
        return first_line[: limit - 3] + "..."
    return first_line


def _print_table(rows: list[dict[str, Any]]) -> None:
    headers = ["Task", "Model", "Verdict", "Score", "Duration", "Failure"]
    widths = [len(header) for header in headers]
    for row in rows:
        values = [
            str(row["task"]),
            str(row["model"]),
            str(row["verdict"]),
            f"{row['score']:.1f}",
            f"{row['duration_seconds']:.3f}s",
            _short_failure(row.get("failure_summary")),
        ]
        for index, value in enumerate(values):
            widths[index] = max(widths[index], len(value))

    def fmt(values: list[str]) -> str:
        return "  ".join(value.ljust(widths[i]) for i, value in enumerate(values)).rstrip()

    print(fmt(headers))
    print(fmt(["-" * width for width in widths]))
    for row in rows:
        values = [
            str(row["task"]),
            str(row["model"]),
            str(row["verdict"]),
            f"{row['score']:.1f}",
            f"{row['duration_seconds']:.3f}s",
            _short_failure(row.get("failure_summary")),
        ]
        print(fmt(values))


def _cmd_run(args: argparse.Namespace) -> int:
    models_path = _resolve_default_path(args.models, "models.yaml")
    tasks_root = _resolve_default_path(args.tasks_dir, "tasks")
    try:
        models_cfg = load_models_config(models_path)
        adapter = build_adapter(args.model, models_cfg, timeout_seconds=args.timeout)
        if args.task:
            task_list = [load_task(tasks_root / task_id) for task_id in args.task]
        else:
            task_list = discover_tasks(tasks_root)
    except HarnessError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not task_list:
        print(f"error: no tasks found under {tasks_root}", file=sys.stderr)
        return 2

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    trace_root = Path(args.trace_dir) / run_id

    rows: list[dict[str, Any]] = []
    for task in task_list:
        result = run_task(
            task,
            adapter,
            timeout_seconds=args.timeout,
            trace_dir=trace_root,
            grade_fn=lambda workspace, current_task, trace_file: grade_task(
                current_task,
                workspace,
                timeout_seconds=args.verify_timeout,
                trace_path=trace_file,
            ),
        )
        grade = result.grade
        if grade is None:
            if result.status == "timeout":
                summary = f"agent timed out: {result.error or ''}".strip()
            elif result.status == "error":
                summary = result.error or "agent run failed"
            else:
                summary = "verifier did not run"
            grade = GradeResult(
                verdict="FAIL",
                score=0.0,
                duration_seconds=0.0,
                failure_summary=summary,
                exit_code=None,
            )
            result.grade = grade

        rows.append(
            {
                "task": task.task_id,
                "model": args.model,
                "run_status": result.status,
                "verdict": grade.verdict,
                "score": grade.score,
                "duration_seconds": grade.duration_seconds,
                "failure_summary": grade.failure_summary,
                "trace": result.trace_path,
            }
        )

    if args.json:
        print(
            json.dumps(
                {"run_id": run_id, "model": args.model, "results": rows},
                indent=2,
                sort_keys=True,
            )
        )
    else:
        _print_table(rows)
        passed = sum(1 for row in rows if row["verdict"] == "PASS")
        print()
        print(
            f"Summary: {passed}/{len(rows)} passed | model={args.model} | "
            f"run_id={run_id} | traces={trace_root}"
        )

    return 0 if all(row["verdict"] == "PASS" for row in rows) else 1


def _cmd_list(args: argparse.Namespace) -> int:
    models_path = _resolve_default_path(args.models, "models.yaml")
    tasks_root = _resolve_default_path(args.tasks_dir, "tasks")
    try:
        models_cfg = load_models_config(models_path)
        tasks = discover_tasks(tasks_root)
    except HarnessError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print("Tasks:")
    for task in tasks:
        print(f"  {task.task_id}")
    print("Models:")
    for name, entry in sorted(models_cfg["models"].items()):
        adapter = entry.get("adapter", "?") if isinstance(entry, dict) else "?"
        provider = entry.get("provider", "?") if isinstance(entry, dict) else "?"
        print(f"  {name}  (provider={provider}, adapter={adapter})")
    return 0


def _parse_model_names(values: list[str] | None) -> list[str]:
    names: list[str] = []
    for item in values or []:
        for piece in str(item).split(","):
            name = piece.strip()
            if name and name not in names:
                names.append(name)
    return names


def _cmd_benchmark(args: argparse.Namespace) -> int:
    models_path = _resolve_default_path(args.models_file, "models.yaml")
    tasks_root = _resolve_default_path(args.tasks_dir, "tasks")
    model_names = _parse_model_names(args.models)
    if not model_names:
        print("error: --models must list at least one model", file=sys.stderr)
        return 2

    from .reporter import run_benchmark

    try:
        benchmark_kwargs = dict(
            tasks_root=tasks_root,
            models_path=models_path,
            runs_dir=args.runs_dir,
            timeout_seconds=args.timeout,
            verify_timeout_seconds=args.verify_timeout,
            task_ids=args.task,
            report_path=args.report,
            delay_seconds=args.delay_seconds,
        )
        if args.json:
            # Keep stdout machine-readable; live progress still streams to stderr.
            with contextlib.redirect_stdout(sys.stderr):
                summary = run_benchmark(model_names, **benchmark_kwargs)
        else:
            summary = run_benchmark(model_names, **benchmark_kwargs)
    except (HarnessError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0

    print(
        f"{'Model':<32} {'Solved':>8} {'Pass Rate':>10} "
        f"{'Avg Duration':>13} {'Avg Steps':>10} {'Tokens':>9}  Failure Taxonomy"
    )
    print("-" * 120)
    for model in summary["models"]:
        stats = summary["per_model"][model]
        taxonomy = stats["failure_taxonomy"]
        taxonomy_text = ", ".join(
            f"{name}={taxonomy.get(name, 0)}"
            for name in ("assertion_fail", "timeout", "secret_leak", "runtime_error")
        )
        print(
            f"{model:<32} {stats['solved']:>3}/{stats['total']:<4} "
            f"{stats['pass_rate'] * 100:>9.1f}% "
            f"{stats['avg_duration_seconds']:>12.3f}s "
            f"{stats['avg_steps']:>10.2f} {stats['total_tokens']:>9}  {taxonomy_text}"
        )
    print()
    print(
        f"Summary: {len(summary['results'])} runs | run_id={summary['run_id']} | "
        f"summary={summary['summary_path']} | report={summary.get('report_path')}"
    )
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from .reporter import generate_merged_report, generate_report

    try:
        if args.summary:
            summary_path = Path(args.summary)
            if summary_path.is_dir():
                target = generate_merged_report(summary_path, args.out)
            else:
                target = generate_report(summary_path, args.out)
            source_label = str(summary_path)
        else:
            runs_dir = Path(args.runs_dir)
            target = generate_merged_report(runs_dir, args.out)
            source_label = str(runs_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote {target} from {source_label}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m harness.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run evaluation tasks")
    run_parser.add_argument("--model", required=True, help="model key from models.yaml")
    run_parser.add_argument("--tasks-dir", default="tasks")
    run_parser.add_argument("--models", default="models.yaml")
    run_parser.add_argument(
        "--timeout", type=float, default=120.0, help="agent timeout seconds (default: 120)"
    )
    run_parser.add_argument(
        "--verify-timeout", type=float, default=30.0, help="verifier timeout seconds"
    )
    run_parser.add_argument("--trace-dir", default="runs")
    run_parser.add_argument(
        "--task",
        action="append",
        default=None,
        help="limit run to a task id (repeatable)",
    )
    run_parser.add_argument("--json", action="store_true", help="emit JSON summary")
    run_parser.set_defaults(func=_cmd_run)

    list_parser = subparsers.add_parser("list", help="list tasks and configured models")
    list_parser.add_argument("--tasks-dir", default="tasks")
    list_parser.add_argument("--models", default="models.yaml")
    list_parser.set_defaults(func=_cmd_list)

    benchmark_parser = subparsers.add_parser(
        "benchmark", help="run a model x task benchmark matrix and write REPORT.md"
    )
    benchmark_parser.add_argument(
        "--models",
        nargs="+",
        action="extend",
        required=True,
        help="model key(s) from models.yaml (repeatable or comma-separated)",
    )
    benchmark_parser.add_argument(
        "--models-file",
        "--models-config",
        dest="models_file",
        default="models.yaml",
        help="path to models YAML config",
    )
    benchmark_parser.add_argument("--tasks-dir", default="tasks")
    benchmark_parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="per-task agent timeout seconds (default: 120)",
    )
    benchmark_parser.add_argument(
        "--verify-timeout", type=float, default=30.0, help="verifier timeout seconds"
    )
    benchmark_parser.add_argument(
        "--delay-seconds",
        type=float,
        default=1.5,
        help="pause between benchmark tasks to avoid rate limits (default: 1.5s)",
    )
    benchmark_parser.add_argument(
        "--runs-dir",
        "--trace-dir",
        dest="runs_dir",
        default="runs",
        help="directory for run summaries and traces",
    )
    benchmark_parser.add_argument(
        "--report", default="REPORT.md", help="path for generated Markdown report"
    )
    benchmark_parser.add_argument(
        "--task",
        action="append",
        default=None,
        help="limit benchmark to a task id (repeatable)",
    )
    benchmark_parser.add_argument("--json", action="store_true", help="emit summary JSON")
    benchmark_parser.set_defaults(func=_cmd_benchmark)

    report_parser = subparsers.add_parser(
        "report", help="render REPORT.md from a benchmark summary.json"
    )
    report_parser.add_argument(
        "--summary", default=None, help="path to runs/<run_id>/summary.json"
    )
    report_parser.add_argument(
        "--runs-dir", default="runs", help="directory containing benchmark runs"
    )
    report_parser.add_argument(
        "--out",
        "--report",
        dest="out",
        default="REPORT.md",
        help="output Markdown report path",
    )
    report_parser.set_defaults(func=_cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
