"""Request and response models for the run endpoints."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.core.constants import MAX_HOURS_PER_POINT
from app.schemas.messages import ChatEntryOut

NOTE_MAX_LENGTH = 200

class StepOut(BaseModel):
    key: Literal["setup", "qna", "specs", "tasks"]
    name: str
    state: Literal["not_started", "current", "done"]
    progress: str


class RunOut(BaseModel):
    run_id: str
    project_id: str
    run_number: int
    note: str | None
    start_date: date | None 
    target_end_date: date | None
    hours_per_point: float
    status: str
    current_stage_no: int
    failed_step: str | None
    error: str | None
    steps: list[StepOut]
    task_source_versions: dict[str, int] | None
    final_source_versions: dict[str, int] | None
    draft_list_no: int | None
    final_list_no: int | None
    schedule_overflow: bool
    overflow_working_days: int  
    tasks_finalized_at: datetime | None
    specs_changed_since_tasks: bool  # for the draft list if present, else the final list
    created_at: datetime
    updated_at: datetime


class RunUpdate(BaseModel):
    """PATCH /runs/{id}: only the fields sent change. Dates and hours_per_point can't be null."""
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=NOTE_MAX_LENGTH)] | None = None
    start_date: date | None = None
    target_end_date: date | None = None
    hours_per_point: Annotated[float, Field(gt=0, le=MAX_HOURS_PER_POINT)] | None = None

    @model_validator(mode="after")
    def _required_not_null(self) -> "RunUpdate":
        for name in ("start_date", "target_end_date", "hours_per_point"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class RunListOut(BaseModel):
    runs: list[RunOut]


class RunMessageResponse(BaseModel):
    run_id: str
    status: str
    stage_no: int
    question: ChatEntryOut | None = None


class StageDocument(BaseModel):
    doc: str
    version: int
    stage_no: int


class RunStatusResponse(BaseModel):
    run_id: str
    status: str
    stage_no: int
    active_agent: str | None = None
    question: ChatEntryOut | None = None
    documents: list[StageDocument]
    error: str | None = None


class MessagesOut(BaseModel):
    run_id: str
    current_stage_no: int
    messages: list[ChatEntryOut]


class DocumentVersionOut(BaseModel):
    version: int
    stage_no: int
    created_at: datetime


class DocumentOut(BaseModel):
    doc: str
    display_name: str
    file_name: str
    latest_version: int
    versions: list[DocumentVersionOut]  # newest first


class DocumentsOut(BaseModel):
    documents: list[DocumentOut]
