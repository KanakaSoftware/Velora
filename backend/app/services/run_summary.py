"""Run steps, project status, latest run and needs-attention cards, computed from loaded rows."""

from datetime import date, datetime, timezone

from app.db.models import FailedStep, Project, Run, RunStatus
from app.repositories.tasks import TaskCounts

MAX_ATTENTION_CARDS = 6

QNA_STATUSES = {RunStatus.QNA_RUNNING, RunStatus.QNA_WAITING}
SPEC_STATUSES = {RunStatus.GENERATING_SPEC, RunStatus.SPEC_READY}
TASK_STATUSES = {RunStatus.GENERATING_TASKS, RunStatus.TASKS_DRAFT}

_STEP_NAMES = {
    "setup": "Setup",
    "qna":   "Pick my Brain",
    "specs": "Specs",
    "tasks": "Tasks",
}
_FAILED_STEP_KEY = {FailedStep.QNA: "qna", FailedStep.SPEC: "specs"}
_FAILED_WHILE = {FailedStep.QNA: "asking questions", FailedStep.SPEC: "generating specs"}


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def _mm_dd(d: date) -> str:
    return f"{d:%m-%d}"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _setup_progress(run: Run, today: date) -> str:
    return " · ".join(p for p in (_date_progress(run, today), _sources_progress(run)) if p)


def _date_progress(run: Run, today: date) -> str:
    if run.start_date is None:  # `created`: the dates come with the first message
        return ""
    if today < run.start_date:
        return f"Starts {_mm_dd(run.start_date)}"
    if today > run.target_end_date and not run.final_list_no:  # a run with a saved list is finished
        return f"Overdue since {_mm_dd(run.target_end_date)}"
    n = (run.target_end_date - run.start_date).days + 1
    d = min(max((today - run.start_date).days + 1, 1), n)
    return f"Day {d} of {n}"


def _sources_progress(run: Run) -> str:
    request = next((m for m in run.messages if m["kind"] == "request"), None)
    if request is None:
        return ""
    parts = []
    if request.get("repo_url"):
        parts.append("1 repo")
    if request.get("attachments"):
        parts.append(_plural(len(request["attachments"]), "doc"))
    if request["content"]:
        parts.append("text")
    return " · ".join(parts)


def _tasks_progress(run: Run, counts: TaskCounts) -> str:
    if run.status == RunStatus.GENERATING_TASKS:
        return "Creating cards…"
    if run.status == RunStatus.TASKS_DRAFT:
        return _plural(counts.draft, "card")
    return f"{counts.done} of {counts.total} done"


def compute_steps(run: Run, max_doc_version: int | None, today: date, counts: TaskCounts | None = None) -> list[dict]:
    """The four steps of a run: {key, name, state, progress}."""
    has_output = any(m["kind"] == "output" for m in run.messages)
    answered = sum(1 for m in run.messages if m["kind"] == "answer")

    current = {
        "setup": run.status == RunStatus.CREATED,
        "qna": run.status in QNA_STATUSES,
        "specs": run.status in SPEC_STATUSES,
        "tasks": run.status in TASK_STATUSES,
    }
    done = {
        "setup": run.status != RunStatus.CREATED,
        # Q&A finished at least once (a run that failed generating specs got past it).
        "qna": has_output or run.status == RunStatus.GENERATING_SPEC or run.failed_step == FailedStep.SPEC,
        "specs": bool(run.draft_list_no or run.final_list_no) or run.status == RunStatus.GENERATING_TASKS,
        "tasks": bool(run.final_list_no),
    }
    progress = {
        "setup": _setup_progress(run, today),
        "qna": f"{answered} answered",
        "specs": "Generating…" if run.status == RunStatus.GENERATING_SPEC
                 else f"v{max_doc_version or 0} · stage {run.current_stage_no}",
        "tasks": _tasks_progress(run, counts or TaskCounts()),
    }
    failed_key = _FAILED_STEP_KEY.get(run.failed_step) if run.status == RunStatus.FAILED else None

    steps = []
    for key, name in _STEP_NAMES.items():
        if key == failed_key:
            state, text = "current", "Failed"
        elif current.get(key):
            state, text = "current", progress[key]
        elif done.get(key):
            state, text = "done", progress[key]
        else:
            state, text = "not_started", ""
        steps.append({"key": key, "name": name, "state": state, "progress": text})
    return steps


def project_status(runs: list[Run]) -> str:
    """clarifying | in_progress | ready | draft, over the project's non-deleted runs."""
    statuses = {r.status for r in runs if r.status != RunStatus.FAILED}
    if statuses & QNA_STATUSES:
        return "clarifying"
    if statuses & (SPEC_STATUSES | TASK_STATUSES):
        return "in_progress"
    started = [r for r in runs if r.status not in (RunStatus.CREATED, RunStatus.FAILED)]
    if started and all(r.final_list_no for r in started):
        return "ready"
    return "draft"


def latest_run(
    runs: list[Run], max_versions: dict[str, int], today: date, task_counts: dict[str, TaskCounts] | None = None
) -> dict | None:
    if not runs:
        return None
    run = max(runs, key=lambda r: r.run_number)
    if run.status == RunStatus.TASKS_FINALIZED:
        date_line = f"finalized {_mm_dd(run.tasks_finalized_at)}"
    elif run.start_date is None:
        date_line = "not started"
    elif today < run.start_date:
        date_line = f"starts {_mm_dd(run.start_date)}"
    else:
        date_line = f"due {_mm_dd(run.target_end_date)}"
    return {
        "run_id": run.session_id,
        "run_number": run.run_number,
        "status": run.status,
        "steps": compute_steps(run, max_versions.get(run.session_id), today, (task_counts or {}).get(run.session_id)),
        "date_line": date_line,
    }


def needs_attention(projects: list[Project], runs: list[Run]) -> list[dict]:
    """One card per run with a reason, newest run activity first, at most MAX_ATTENTION_CARDS."""
    names = {p.id: p.name for p in projects}
    cards = []
    for run in sorted(runs, key=lambda r: r.updated_at, reverse=True):
        if run.status == RunStatus.FAILED:
            reason = "failed"
            text = f"Run {run.run_number} failed while {_FAILED_WHILE.get(run.failed_step, 'generating specs')}"
        elif run.status == RunStatus.QNA_WAITING:
            reason, text = "waiting_for_answer", f"Run {run.run_number} is waiting for your answer"
        elif run.status == RunStatus.TASKS_DRAFT:
            reason, text = "task_draft", f"Run {run.run_number} has a task draft to review"
        else:
            continue
        cards.append({
            "project_id": run.project_id,
            "project_name": names[run.project_id],
            "run_id": run.session_id,
            "run_number": run.run_number,
            "reason": reason,
            "text": text,
        })
    return cards[:MAX_ATTENTION_CARDS]
