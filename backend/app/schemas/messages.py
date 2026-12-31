"""Chat entries stored in runs.messages, and helpers that build each kind."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.db.base import utcnow

# Shown in the output entry ("Specification, HLD and LLD are ready").
DOC_LABELS: dict[str, str] = {
    "specification":      "Specification",
    "hld":                "HLD",
    "lld":                "LLD",
    "design_patterns":    "Design patterns",
    "infra":              "Infrastructure",
    "project_management": "Project plan",
    "backend_testing":    "Backend testing",
    "frontend_testing":   "Frontend testing",
    "e2e_testing":        "E2E testing",
    "ui_design":          "UI design",
}

# User-safe text of the error entry, by error_code.
ERROR_TEXTS: dict[str, str] = {
    "qna_failed":  "Pick my Brain failed. Please start a new run.",
    "spec_failed": "Spec generation failed. Please start a new run.",
    "interrupted": "The server stopped this run. Please start a new run.",
    "tasks_failed": "Creating task cards failed. Please try again.",
    "model_error": "The AI model couldn't complete the request. Check the model in Settings.",
    "model_output_error": (
        "The AI model's reply couldn't be used, even after a retry. A more capable model may be needed."
    ),
}

# error_code when the model couldn't read the uploaded files; its text names them.
FILES_UNREADABLE = "files_unreadable"

# Text of the `interrupted` error entry when the server stopped task card creation (the run isn't failed).
TASKS_INTERRUPTED_TEXT = "Creating task cards was interrupted. Please try again."

Role = Literal["user", "ai", "system"]
Kind = Literal["request", "question", "answer", "reply", "feedback", "output", "error"]


class ChatEntry(BaseModel):
    """Common fields; kind-specific fields (attachments, recommendation…) are extras."""
    model_config = ConfigDict(extra="allow")

    seq: int = 0  # assigned by runs.append_message
    stage_no: int
    role: Role
    kind: Kind
    content: str
    created_at: str


class ChatEntryOut(ChatEntry):
    """A chat entry as returned by the API: attachments without their storage keys."""

    @model_validator(mode="before")
    @classmethod
    def _drop_storage_keys(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("attachments"):
            data = {**data, "attachments": [{"name": a["name"]} for a in data["attachments"]]}
        return data


def _now_iso() -> str:
    return utcnow().isoformat(timespec="seconds").replace("+00:00", "Z")


def _entry(stage_no: int, role: Role, kind: Kind, content: str, **extra: Any) -> dict:
    """Validated entry dict; extras that don't apply (None) are left out."""
    fields = {k: v for k, v in extra.items() if v is not None}
    return ChatEntry(
        stage_no=stage_no, role=role, kind=kind, content=content, created_at=_now_iso(), **fields
    ).model_dump()


def make_request_entry(
    stage_no: int,
    content: str,
    attachments: list[dict] | None = None,
    repo_url: str | None = None,
    repo_branch: str | None = None,
    unread_images: list[str] | None = None,
) -> dict:
    """unread_images: names of the documents whose pictures the model can't read."""
    return _entry(
        stage_no, "user", "request", content,
        attachments=attachments or None, repo_url=repo_url, repo_branch=repo_branch,
        unread_images=unread_images or None,
    )


def make_question_entry(
    stage_no: int,
    message: str,
    question: str,
    recommendation: str,
    is_final_check: bool,
    kind_detail: str = "question",
) -> dict:
    """kind_detail: question, permission, confirm_value or conflict."""
    content = (f"{message}\n\n" if message else "") + question
    return _entry(
        stage_no, "ai", "question", content,
        recommendation=recommendation, is_final_check=is_final_check, kind_detail=kind_detail,
    )


def make_answer_entry(
    stage_no: int,
    content: str,
    saved: list[dict],
    not_saved_reason: str | None = None,
    stopped_questions: bool = False,
) -> dict:
    """saved: [{topic, value, status}] saved from this reply; not_saved_reason applies when it is empty."""
    return _entry(
        stage_no, "user", "answer", content,
        status="saved" if saved else "not_saved",
        saved=saved,
        not_saved_reason=None if saved else not_saved_reason,
        stopped_questions=True if stopped_questions else None,
    )


def make_reply_entry(stage_no: int, content: str) -> dict:
    """An AI message that answers the user but asks nothing."""
    return _entry(stage_no, "ai", "reply", content)


def make_feedback_entry(
    stage_no: int, content: str, attachments: list[dict] | None = None, unread_images: list[str] | None = None
) -> dict:
    return _entry(
        stage_no, "user", "feedback", content,
        attachments=attachments or None, unread_images=unread_images or None,
    )


def make_output_entry(stage_no: int, documents: list[dict]) -> dict:
    """documents: [{doc, version}] produced in this stage, in display order (at least one)."""
    labels = [DOC_LABELS.get(d["doc"], d["doc"]) for d in documents]
    if len(labels) == 1:
        content = f"{labels[0]} is ready"
    else:
        content = f"{', '.join(labels[:-1])} and {labels[-1]} are ready"
    return _entry(stage_no, "ai", "output", content, documents=documents)


def make_tasks_output_entry(
    stage_no: int,
    content: str,
    task_count: int | None = None,
    missing_items: list[str] | None = None,
    overflow_working_days: int | None = None,
    projected_end: str | None = None,
) -> dict:
    """Output entry of task generation ("{n} task cards are ready") or of Save ("Task list saved…").
    overflow_working_days and projected_end are set only when the generated plan is late."""
    return _entry(
        stage_no, "ai", "output", content, task_count=task_count, missing_items=missing_items or None,
        overflow_working_days=overflow_working_days or None,
        projected_end=projected_end if overflow_working_days else None,
    )


def make_error_entry(stage_no: int, error_code: str, content: str | None = None) -> dict:
    """content overrides the default text of error_code."""
    return _entry(stage_no, "system", "error", content or ERROR_TEXTS[error_code], error_code=error_code)
