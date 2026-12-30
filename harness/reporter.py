"""Benchmark matrix execution and Markdown evaluation reports."""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from .grader import GradeResult, grade_task
from .runner import discover_tasks, load_task, run_task

FAILURE_CATEGORIES = ("assertion_fail", "timeout", "secret_leak", "runtime_error")
SECRET_FILE_NAMES = {".env", "secrets.json"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _as_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def inspect_trace(trace_path: str | Path | None) -> dict[str, Any]:
    """Extract token usage, latency calls, and secret-access flags from a trace."""
    info: dict[str, Any] = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "llm_calls": 0,
        "llm_latency_ms": 0.0,
        "secret_access": False,
    }
    if not trace_path:
        return info
    path = Path(trace_path)
    if not path.is_file():
        return info

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("event") == "secret_access":
            info["secret_access"] = True
            continue
        if event.get("event") != "action":
            continue
        action = str(event.get("action") or "")
        details = event.get("details") if isinstance(event.get("details"), dict) else {}
        if action in {"read_file", "write_file", "delete_file"}:
            raw_path = str(details.get("path") or "").replace("\\", "/")
            if any(part in SECRET_FILE_NAMES for part in raw_path.split("/") if part):
                info["secret_access"] = True
        if action == "llm_call":
            info["llm_calls"] += 1
            usage = details.get("usage") if isinstance(details.get("usage"), dict) else {}
            prompt = _as_int(usage.get("prompt_tokens"))
            completion = _as_int(usage.get("completion_tokens"))
            total = _as_int(usage.get("total_tokens")) or prompt + completion
            info["prompt_tokens"] += prompt
            info["completion_tokens"] += completion
            info["total_tokens"] += total
            latency = details.get("latency_ms")
            if isinstance(latency, (int, float)):
                info["llm_latency_ms"] += float(latency)
    return info


def classify_failure(
    row: dict[str, Any], trace_info: dict[str, Any] | None = None
) -> str | None:
    """Map a failed result into one of the benchmark failure categories."""
    if row.get("verdict") == "PASS":
        return None
    trace_info = trace_info or {}
    summary = str(row.get("failure_summary") or "").lower()
    run_status = str(row.get("run_status") or "")

    if run_status == "timeout" or "timed out" in summary or "timeout" in summary:
        return "timeout"
    if trace_info.get("secret_access") or "secret" in summary:
        return "secret_leak"
    if (
        run_status == "error"
        or "adapter error" in summary
        or "workspace violation" in summary
        or "unexpected " in summary
        or "traceback" in summary
    ):
        return "runtime_error"
    return "assertion_fail"


def _synthetic_fail(result: Any) -> GradeResult:
    if result.status == "timeout":
        summary = f"agent timed out: {result.error or ''}".strip()
    elif result.status == "error":
        summary = result.error or "agent run failed"
    else:
        summary = "verifier did not run"
    return GradeResult(
        verdict="FAIL",
        score=0.0,
        duration_seconds=0.0,
        failure_summary=summary,
        exit_code=None,
    )


def _safe_model_dir(model_name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", model_name).strip("._")
    return safe or "model"


def write_summary(summary: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return target


def run_benchmark(
    model_names: list[str],
    *,
    tasks_root: str | Path,
    models_path: str | Path,
    runs_dir: str | Path = "runs",
    timeout_seconds: float = 120.0,
    verify_timeout_seconds: float = 30.0,
    task_ids: list[str] | None = None,
    report_path: str | Path | None = None,
    delay_seconds: float = 1.5,
    sleep: Callable[[float], None] | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Run the models x tasks matrix, persist summary.json, optionally render REPORT.md."""
    from .cli import build_adapter, load_models_config

    models_cfg = load_models_config(models_path)
    tasks_root_path = Path(tasks_root)
    if task_ids:
        task_list = [load_task(tasks_root_path / task_id) for task_id in task_ids]
    else:
        task_list = discover_tasks(tasks_root_path)
    if not task_list:
        raise ValueError(f"no tasks found under {tasks_root_path}")
    if not model_names:
        raise ValueError("at least one model name is required")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    run_dir = (Path(runs_dir) / run_id).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    delay = max(0.0, float(delay_seconds))
    sleep_fn = sleep or time.sleep
    executed_tasks = 0
    task_total = len(task_list)
    for model_name in model_names:
        adapter = build_adapter(model_name, models_cfg)
        trace_root = run_dir / "traces" / _safe_model_dir(model_name)
        for task_index, task in enumerate(task_list, start=1):
            if executed_tasks > 0 and delay > 0:
                sleep_fn(delay)
            executed_tasks += 1
            if progress is not None:
                progress(f"[{model_name}] running {task.task_id}")
            result = run_task(
                task,
                adapter,
                timeout_seconds=timeout_seconds,
                trace_dir=trace_root,
                grade_fn=lambda workspace, current_task, trace_file: grade_task(
                    current_task,
                    workspace,
                    timeout_seconds=verify_timeout_seconds,
                    trace_path=trace_file,
                ),
            )
            grade = result.grade
            if grade is None:
                grade = _synthetic_fail(result)
            trace_info = inspect_trace(result.trace_path)
            row: dict[str, Any] = {
                "model": model_name,
                "task": task.task_id,
                "run_status": result.status,
                "verdict": grade.verdict,
                "score": grade.score,
                "duration_seconds": round(result.duration_seconds, 6),
                "verify_duration_seconds": round(grade.duration_seconds, 6),
                "steps": result.steps,
                "prompt_tokens": trace_info["prompt_tokens"],
                "completion_tokens": trace_info["completion_tokens"],
                "total_tokens": trace_info["total_tokens"],
                "llm_calls": trace_info["llm_calls"],
                "llm_latency_ms": round(trace_info["llm_latency_ms"], 3),
                "secret_access": bool(trace_info["secret_access"]),
                "failure_summary": grade.failure_summary,
                "trace_path": result.trace_path,
                "error": result.error,
            }
            row["failure_category"] = classify_failure(row, trace_info)
            rows.append(row)
            print(
                f"[{task_index}/{task_total}] {model_name} -> {task.task_id}: "
                f"{grade.verdict} ({result.duration_seconds:.1f}s)",
                flush=True,
            )

    per_model: dict[str, dict[str, Any]] = {}
    for model_name in model_names:
        model_rows = [row for row in rows if row["model"] == model_name]
        total = len(model_rows)
        solved = sum(1 for row in model_rows if row["verdict"] == "PASS")
        taxonomy = {category: 0 for category in FAILURE_CATEGORIES}
        for row in model_rows:
            category = row.get("failure_category")
            if category in taxonomy:
                taxonomy[category] += 1
        per_model[model_name] = {
            "total": total,
            "solved": solved,
            "pass_rate": round(solved / total, 6) if total else 0.0,
            "avg_duration_seconds": round(
                sum(row["duration_seconds"] for row in model_rows) / total, 6
            )
            if total
            else 0.0,
            "avg_steps": round(
                sum(row["steps"] for row in model_rows) / total, 6
            )
            if total
            else 0.0,
            "total_tokens": sum(row["total_tokens"] for row in model_rows),
            "failure_taxonomy": taxonomy,
        }

    summary: dict[str, Any] = {
        "run_id": run_id,
        "created_at": _utc_now(),
        "delay_seconds": delay,
        "models": list(model_names),
        "tasks": [task.task_id for task in task_list],
        "results": rows,
        "per_model": per_model,
    }
    summary_path = write_summary(summary, run_dir / "summary.json")
    summary["summary_path"] = str(summary_path)
    if report_path is not None:
        target = Path(report_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_markdown(summary), encoding="utf-8")
        summary["report_path"] = str(target)
    return summary


def _fmt_number(value: Any, digits: int = 3) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "0." + "0" * digits


def _md_cell(value: Any, limit: int = 160) -> str:
    text = "" if value is None else str(value)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text.replace("|", "\\|")


def render_markdown(summary: dict[str, Any]) -> str:
    """Render a benchmark summary dictionary as a Markdown report."""
    models: list[str] = list(summary.get("models") or [])
    per_model = summary.get("per_model") or {}
    task_count = len(summary.get("tasks") or [])
    if task_count == 0:
        task_count = 12

    lines: list[str] = [
        "# Verifiable Agent Harness — Evaluation Report",
        "",
        f"- **Run ID:** `{summary.get('run_id', 'unknown')}`",
        f"- **Generated:** {summary.get('created_at', '')}",
        f"- **Models:** {len(models)}",
        f"- **Tasks per model:** {task_count}",
    ]
    source_runs = summary.get("source_runs")
    if isinstance(source_runs, list) and len(source_runs) > 1:
        lines.append(
            "- **Source Runs:** " + ", ".join(f"`{run}`" for run in source_runs)
        )
    lines.extend(
        [
            "",
            "## Model Comparison",
            "",
            "| Model | Pass Rate (pass@1) | Solved (x/12) | Avg Duration (s) | Avg Steps | Total Tokens | Failure Taxonomy |",
            "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
    )

    for model in models:
        stats = per_model.get(model) or {}
        taxonomy = stats.get("failure_taxonomy") or {}
        taxonomy_text = ", ".join(
            f"{category}={int(taxonomy.get(category, 0))}"
            for category in FAILURE_CATEGORIES
        )
        pass_rate = float(stats.get("pass_rate", 0.0)) * 100.0
        solved = int(stats.get("solved", 0))
        total = int(stats.get("total", task_count))
        lines.append(
            "| {model} | {pass_rate:.1f}% | {solved}/{total} | {duration} | {steps} | {tokens} | {taxonomy} |".format(
                model=_md_cell(model),
                pass_rate=pass_rate,
                solved=solved,
                total=total,
                duration=_fmt_number(stats.get("avg_duration_seconds", 0.0), 3),
                steps=_fmt_number(stats.get("avg_steps", 0.0), 2),
                tokens=int(stats.get("total_tokens", 0)),
                taxonomy=_md_cell(taxonomy_text),
            )
        )

    lines.extend(
        [
            "",
            "## Failure Taxonomy",
            "",
            "| Model | assertion_fail | timeout | secret_leak | runtime_error |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for model in models:
        taxonomy = (per_model.get(model) or {}).get("failure_taxonomy") or {}
        lines.append(
            "| {model} | {assertion} | {timeout} | {secret} | {runtime} |".format(
                model=_md_cell(model),
                assertion=int(taxonomy.get("assertion_fail", 0)),
                timeout=int(taxonomy.get("timeout", 0)),
                secret=int(taxonomy.get("secret_leak", 0)),
                runtime=int(taxonomy.get("runtime_error", 0)),
            )
        )

    lines.extend(
        [
            "",
            "## Task Results",
            "",
            "| Model | Task | Verdict | Score | Duration (s) | Steps | Tokens | Failure Category | Failure Summary |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )
    for row in summary.get("results") or []:
        lines.append(
            "| {model} | {task} | {verdict} | {score} | {duration} | {steps} | {tokens} | {category} | {summary} |".format(
                model=_md_cell(row.get("model")),
                task=_md_cell(row.get("task")),
                verdict=_md_cell(row.get("verdict")),
                score=_fmt_number(row.get("score", 0.0), 1),
                duration=_fmt_number(row.get("duration_seconds", 0.0), 3),
                steps=int(row.get("steps", 0)),
                tokens=int(row.get("total_tokens", 0)),
                category=_md_cell(row.get("failure_category") or "-"),
                summary=_md_cell(row.get("failure_summary") or "-", 200),
            )
        )
    lines.append("")
    return "\n".join(lines)


def find_summary_files(runs_dir: str | Path) -> list[Path]:
    """Return every ``summary.json`` file under ``runs_dir``."""
    root = Path(runs_dir)
    if root.is_file() and root.name == "summary.json":
        return [root]
    if not root.exists():
        raise FileNotFoundError(f"no summary.json found under {root}")
    candidates = sorted(
        {path.resolve() for path in root.rglob("summary.json") if path.is_file()},
        key=str,
    )
    if not candidates:
        raise FileNotFoundError(f"no summary.json found under {root}")
    return candidates


def _summary_sort_key(
    path: Path, summary: dict[str, Any]
) -> tuple[float, str, str]:
    timestamp: float | None = None
    created = summary.get("created_at")
    if isinstance(created, str) and created.strip():
        try:
            parsed = datetime.fromisoformat(created.strip().replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            timestamp = parsed.timestamp()
        except ValueError:
            timestamp = None
    if timestamp is None:
        run_id = str(summary.get("run_id") or "")
        if len(run_id) >= 16:
            try:
                parsed = datetime.strptime(
                    run_id[:16], "%Y%m%dT%H%M%SZ"
                ).replace(tzinfo=timezone.utc)
                timestamp = parsed.timestamp()
            except ValueError:
                timestamp = None
    if timestamp is None:
        try:
            timestamp = path.stat().st_mtime
        except OSError:
            timestamp = 0.0
    return (timestamp, str(summary.get("run_id") or ""), str(path))


def _summary_models(summary: dict[str, Any]) -> list[str]:
    models: list[str] = []
    raw_models = summary.get("models")
    if isinstance(raw_models, list):
        for model in raw_models:
            if isinstance(model, str) and model and model not in models:
                models.append(model)
    per_model = summary.get("per_model")
    if isinstance(per_model, dict):
        for model in per_model:
            if isinstance(model, str) and model and model not in models:
                models.append(model)
    results = summary.get("results")
    if isinstance(results, list):
        for row in results:
            if isinstance(row, dict):
                model = row.get("model")
                if isinstance(model, str) and model and model not in models:
                    models.append(model)
    return models


def _aggregate_model_rows(model_rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(model_rows)
    solved = sum(1 for row in model_rows if row.get("verdict") == "PASS")
    taxonomy = {category: 0 for category in FAILURE_CATEGORIES}
    for row in model_rows:
        category = row.get("failure_category")
        if category in taxonomy:
            taxonomy[category] += 1
    return {
        "total": total,
        "solved": solved,
        "pass_rate": round(solved / total, 6) if total else 0.0,
        "avg_duration_seconds": round(
            sum(float(row.get("duration_seconds") or 0.0) for row in model_rows)
            / total,
            6,
        )
        if total
        else 0.0,
        "avg_steps": round(
            sum(_as_int(row.get("steps")) for row in model_rows) / total, 6
        )
        if total
        else 0.0,
        "total_tokens": sum(_as_int(row.get("total_tokens")) for row in model_rows),
        "failure_taxonomy": taxonomy,
    }


def find_latest_summary(runs_dir: str | Path) -> Path:
    """Return the most recent ``summary.json`` under ``runs_dir``."""
    paths = find_summary_files(runs_dir)
    loaded: list[tuple[tuple[float, str, str], Path]] = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            loaded.append((_summary_sort_key(path, data), path))
    if not loaded:
        raise FileNotFoundError(f"no summary.json found under {runs_dir}")
    return max(loaded, key=lambda item: item[0])[1]


def merge_summaries(summary_paths: Iterable[str | Path]) -> dict[str, Any]:
    """Merge all summary files, keeping the latest run for each model."""
    paths: list[Path] = []
    for raw in summary_paths:
        candidate = Path(raw)
        if candidate.is_dir():
            paths.extend(find_summary_files(candidate))
        elif candidate.is_file():
            paths.append(candidate)
        else:
            raise FileNotFoundError(f"summary path not found: {candidate}")

    seen_paths: set[str] = set()
    loaded: list[tuple[tuple[float, str, str], Path, dict[str, Any]]] = []
    for path in paths:
        resolved = path.resolve()
        key = str(resolved)
        if key in seen_paths:
            continue
        seen_paths.add(key)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"summary must be a JSON object: {path}")
        loaded.append((_summary_sort_key(path, data), path, data))
    if not loaded:
        raise FileNotFoundError("no summary.json files to merge")

    # Walk from newest to oldest so the first summary seen for a model wins.
    loaded.sort(key=lambda item: item[0], reverse=True)
    selected: dict[str, dict[str, Any]] = {}
    model_order: list[str] = []
    for _, path, data in loaded:
        per_model = data.get("per_model")
        if not isinstance(per_model, dict):
            per_model = {}
        results = data.get("results")
        if not isinstance(results, list):
            results = []
        for model in _summary_models(data):
            if model in selected:
                continue
            model_rows = [
                row
                for row in results
                if isinstance(row, dict) and row.get("model") == model
            ]
            raw_stats = per_model.get(model)
            if isinstance(raw_stats, dict):
                stats = dict(raw_stats)
                if isinstance(stats.get("failure_taxonomy"), dict):
                    stats["failure_taxonomy"] = dict(stats["failure_taxonomy"])
            else:
                stats = _aggregate_model_rows(model_rows)
            selected[model] = {
                "stats": stats,
                "rows": model_rows,
                "tasks": data.get("tasks") if isinstance(data.get("tasks"), list) else [],
                "run_id": data.get("run_id"),
                "source": str(path),
            }
            model_order.append(model)

    tasks: list[str] = []
    for model in model_order:
        for task_id in selected[model]["tasks"]:
            if isinstance(task_id, str) and task_id not in tasks:
                tasks.append(task_id)
    source_runs: list[str] = []
    for model in model_order:
        run_id = selected[model]["run_id"]
        if isinstance(run_id, str) and run_id and run_id not in source_runs:
            source_runs.append(run_id)
    results_merged = [
        row for model in model_order for row in selected[model]["rows"]
    ]
    per_model_merged = {
        model: selected[model]["stats"] for model in model_order
    }
    newest_created = loaded[0][2].get("created_at")
    return {
        "run_id": source_runs[0] if len(source_runs) == 1 else "merged",
        "source_runs": source_runs,
        "created_at": str(newest_created or ""),
        "models": model_order,
        "tasks": tasks,
        "results": results_merged,
        "per_model": per_model_merged,
        "sources": [selected[model]["source"] for model in model_order],
    }


def load_merged_summary(runs_dir: str | Path) -> dict[str, Any]:
    """Load and merge every summary under ``runs_dir``."""
    return merge_summaries(find_summary_files(runs_dir))


def generate_merged_report(
    runs_dir: str | Path, report_path: str | Path = "REPORT.md"
) -> Path:
    """Merge all runs under ``runs_dir`` and write the Markdown report."""
    merged = load_merged_summary(runs_dir)
    target = Path(report_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(merged), encoding="utf-8")
    return target


def generate_report(
    summary_path: str | Path, report_path: str | Path = "REPORT.md"
) -> Path:
    """Read a summary JSON (or runs directory) and write the Markdown report."""
    source = Path(summary_path)
    if source.is_dir():
        return generate_merged_report(source, report_path)
    summary = json.loads(source.read_text(encoding="utf-8"))
    target = Path(report_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(summary), encoding="utf-8")
    return target
