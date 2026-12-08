"""Our tables: projects, runs, run_documents, tasks and app_settings."""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON, Boolean, Date, Float, ForeignKey, Integer, String, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utcnow
from app.db.types import LongText, UtcDateTime


class RunStatus(StrEnum):
    CREATED = "created"
    QNA_RUNNING = "qna_running"          # Pick my Brain is working
    QNA_WAITING = "qna_waiting"          # a question is pending; waiting for the user's answer
    GENERATING_SPEC = "generating_spec"  # background agent task is running
    SPEC_READY = "spec_ready"
    GENERATING_TASKS = "generating_tasks"  # task cards are being extracted in the background
    TASKS_DRAFT = "tasks_draft"            # a draft task list waits to be saved
    TASKS_FINALIZED = "tasks_finalized"
    FAILED = "failed"


class FailedStep(StrEnum):
    QNA = "qna"
    SPEC = "spec"


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_email: Mapped[str] = mapped_column(String(320), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(LongText)
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class Run(TimestampMixin, Base):
    __tablename__ = "runs"
    __table_args__ = (UniqueConstraint("project_id", "run_number", name="uq_runs_project_id_run_number"),)

    # Also the ADK session ID and part of the storage path.
    session_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", name="fk_runs_project_id_projects"), index=True
    )
    # Owner, from the verified access token. Also the ADK user_id.
    user_email: Mapped[str] = mapped_column(String(320), index=True)
    run_number: Mapped[int] = mapped_column(Integer)  # 1, 2, 3… per project, never reused
    note: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[date | None] = mapped_column(Date)
    target_end_date: Mapped[date | None] = mapped_column(Date)
    hours_per_point: Mapped[float] = mapped_column(Float, default=8)
    requirements: Mapped[str | None] = mapped_column(LongText)
    status: Mapped[str] = mapped_column(String(32), default=RunStatus.CREATED)
    failed_step: Mapped[str | None] = mapped_column(String(16))  # FailedStep, set with status=failed
    error: Mapped[str | None] = mapped_column(LongText)
    current_stage_no: Mapped[int] = mapped_column(Integer, default=0)
    messages: Mapped[list[dict]] = mapped_column(JSON, default=list)  # chat entries (app/schemas/messages.py)
    messages_version: Mapped[int] = mapped_column(Integer, default=0)
    # Task lists: document versions each list was built from, and which list_no is which.
    task_source_versions: Mapped[dict | None] = mapped_column(JSON)
    final_source_versions: Mapped[dict | None] = mapped_column(JSON)
    previous_status: Mapped[str | None] = mapped_column(String(32))  # set while generating_tasks
    draft_list_no: Mapped[int | None] = mapped_column(Integer)
    final_list_no: Mapped[int | None] = mapped_column(Integer)
    next_list_no: Mapped[int] = mapped_column(Integer, default=1)
    schedule_overflow: Mapped[bool] = mapped_column(Boolean, default=False)
    overflow_working_days: Mapped[int] = mapped_column(Integer, default=0)
    tasks_finalized_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class RunDocument(Base):
    """One row per version of each agent output."""
    __tablename__ = "run_documents"

    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.session_id"), primary_key=True)
    session_key: Mapped[str] = mapped_column(String(64), primary_key=True)  # AGENT_OUTPUT_MAP key
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    stage_no: Mapped[int] = mapped_column(Integer)  # the run's current_stage_no at write time
    storage_key: Mapped[str] = mapped_column(String(1024))  # neutral storage path, never a gs:// URL
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)


class Task(TimestampMixin, Base):
    """One task card: an epic, story, task or sub-task of one task list."""
    __tablename__ = "tasks"
    # Also serves as the (run_id, list_no) index.
    __table_args__ = (UniqueConstraint("run_id", "list_no", "item_key", name="uq_tasks_run_id_list_no_item_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.session_id", name="fk_tasks_run_id_runs"))
    list_no: Mapped[int] = mapped_column(Integer)
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tasks.id", name="fk_tasks_parent_id_tasks", ondelete="CASCADE")
    )
    item_type: Mapped[str] = mapped_column(String(8))  # epic | story | task | subtask
    item_key: Mapped[str] = mapped_column(String(16))  # EP-01 | US-01 | T-01 | ST-01
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(LongText)
    type: Mapped[str | None] = mapped_column(String(16))
    persona: Mapped[str | None] = mapped_column(String(200))
    narrative: Mapped[str | None] = mapped_column(LongText)
    linked_br: Mapped[str | None] = mapped_column(String(32))
    acceptance_criteria: Mapped[list[str]] = mapped_column(JSON, default=list)
    spec_refs: Mapped[list[str]] = mapped_column(JSON, default=list)
    depends_on: Mapped[list[str]] = mapped_column(JSON, default=list)  # tasks.id of the same item_type
    estimate: Mapped[float | None] = mapped_column(Float)
    estimate_unit: Mapped[str | None] = mapped_column(String(8))  # points
    priority: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str | None] = mapped_column(String(16))  # board column; null for epics
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_end: Mapped[date | None] = mapped_column(Date)
    position: Mapped[int] = mapped_column(Integer)
    is_edited: Mapped[bool] = mapped_column(Boolean, default=False)


class AppSetting(TimestampMixin, Base):
    """One user's section saved in Settings (model or storage). JSON is kept in Text for any database."""
    __tablename__ = "app_settings"

    user_email: Mapped[str] = mapped_column(String(320), primary_key=True)  # whose setting it is
    name: Mapped[str] = mapped_column(String(32), primary_key=True)  # model | storage
    data: Mapped[str] = mapped_column(LongText)  # JSON object of the non-secret fields
    secrets: Mapped[str | None] = mapped_column(LongText)  # Fernet token of a JSON object of the secret fields
