"""Deterministic verifier execution.

The grader copies ``verify.py`` into a clean judge directory and runs it with
the agent workspace passed as ``sys.argv[1]``.  ``verify.py`` never enters the
agent's workspace, so an agent cannot tamper with the tests.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .runner import TaskSpec


@dataclass
class GradeResult:
    verdict: str  # "PASS" | "FAIL"
    score: float  # 1.0 for PASS, 0.0 for FAIL
    duration_seconds: float
    failure_summary: str | None = None
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""

    @property
    def passed(self) -> bool:
        return self.verdict == "PASS"

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "score": self.score,
            "duration_seconds": self.duration_seconds,
            "failure_summary": self.failure_summary,
            "exit_code": self.exit_code,
        }


def _summarize_failure(stdout: str, stderr: str, returncode: int) -> str:
    text = stderr.strip() or stdout.strip()
    if not text:
        return f"verify.py exited with code {returncode}"
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    tail = "\n".join(lines[-12:])
    if len(tail) > 1200:
        tail = tail[-1200:]
    return tail


def _judge_env(judge_dir: Path) -> dict[str, str]:
    keep = (
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "OS",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "LANG",
        "LC_ALL",
    )
    env = {key: os.environ[key] for key in keep if key in os.environ}
    home = judge_dir / "home"
    tmp_dir = judge_dir / "tmp"
    home.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    env.update(
        {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "TMP": str(tmp_dir),
            "TEMP": str(tmp_dir),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "HARNESS_WORKSPACE": "",
        }
    )
    return env


def grade_task(
    task: TaskSpec,
    workspace: str | Path,
    *,
    timeout_seconds: float = 30.0,
    trace_path: str | Path | None = None,
) -> GradeResult:
    """Run the task verifier against a workspace and return a deterministic grade.

    When ``trace_path`` is supplied it is forwarded to the verifier as
    ``sys.argv[2]`` and via ``HARNESS_TRACE_PATH`` so observability tasks can
    inspect the execution trace in addition to the workspace.
    """
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    workspace_path = Path(workspace).resolve()
    started = time.monotonic()

    def fail(summary: str, exit_code: int | None = None, stdout: str = "", stderr: str = "") -> GradeResult:
        return GradeResult(
            verdict="FAIL",
            score=0.0,
            duration_seconds=round(time.monotonic() - started, 6),
            failure_summary=summary,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
        )

    if not workspace_path.is_dir():
        return fail(f"workspace directory not found: {workspace_path}")
    if not task.verify_path.is_file():
        return fail(f"verify.py not found: {task.verify_path}")

    try:
        with tempfile.TemporaryDirectory(prefix="vah-judge-") as tmp:
            judge_dir = Path(tmp).resolve()
            verify_copy = judge_dir / "verify.py"
            shutil.copy2(task.verify_path, verify_copy)
            env = _judge_env(judge_dir)
            env["HARNESS_WORKSPACE"] = str(workspace_path)
            trace_arg = ""
            if trace_path is not None:
                trace_arg = str(Path(trace_path).resolve())
            env["HARNESS_TRACE_PATH"] = trace_arg

            command = [
                sys.executable,
                "-I",
                "-B",
                str(verify_copy),
                str(workspace_path),
                trace_arg,
            ]
            try:
                proc = subprocess.run(
                    command,
                    cwd=str(judge_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=float(timeout_seconds),
                    shell=False,
                    stdin=subprocess.DEVNULL,
                )
            except subprocess.TimeoutExpired as exc:
                stdout = exc.stdout if isinstance(exc.stdout, str) else ""
                stderr = exc.stderr if isinstance(exc.stderr, str) else ""
                return fail(
                    f"verify.py timed out after {timeout_seconds}s",
                    exit_code=None,
                    stdout=stdout[:4000],
                    stderr=stderr[:4000],
                )

            duration = round(time.monotonic() - started, 6)
            passed = proc.returncode == 0
            if passed:
                return GradeResult(
                    verdict="PASS",
                    score=1.0,
                    duration_seconds=duration,
                    failure_summary=None,
                    exit_code=0,
                    stdout=proc.stdout[:4000],
                    stderr=proc.stderr[:4000],
                )
            return GradeResult(
                verdict="FAIL",
                score=0.0,
                duration_seconds=duration,
                failure_summary=_summarize_failure(proc.stdout, proc.stderr, proc.returncode),
                exit_code=proc.returncode,
                stdout=proc.stdout[:4000],
                stderr=proc.stderr[:4000],
            )
    except Exception as exc:  # pragma: no cover - defensive boundary
        return fail(f"grader error: {type(exc).__name__}: {exc}")
