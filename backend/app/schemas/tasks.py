"""Request and response models for the task card endpoints."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.constants import MAX_ESTIMATE_POINTS

BoardStatus = Literal["backlog", "to_do", "in_progress", "in_review", "done"]
TaskType = Literal["frontend", "backend", "database", "api", "security", "qa", "devops", "documentation"]
ListName = Literal["draft", "final"]
TasksView = Literal["draft", "final", "board"]  # board = every finalized list
Priority = Literal["highest", "high", "medium", "low", "lowest"]  # PRIORITIES

BOARD_STATUSES: tuple[str, ...] = BoardStatus.__args__


def round_points(value: float) -> float:
    """Story points rounded half up to 1 decimal place (2.55 → 2.6)."""
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


class TaskOut(BaseModel):
    """One card. Epics, stories and tasks with children get dates and estimate_total rolled up."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    list_no: int
    parent_id: str | None
    item_type: str
    item_key: str
    title: str
    description: str | None
    type: str | None
    persona: str | None
    narrative: str | None
    linked_br: str | None
    acceptance_criteria: list[str]
    spec_refs: list[str]
    depends_on: list[str]
    estimate: float | None
    estimate_unit: str | None
    priority: Priority | None
    status: str | None
    planned_start: date | None
    planned_end: date | None
    position: int
    is_edited: bool
    estimate_total: float | None = None  # non-leaves: the sum of their leaves' estimates
    stale: bool = False
    superseded: bool = False


class TaskSummary(BaseModel):
    epics: int
    stories: int
    tasks: int
    subtasks: int
    planned_start: date | None
    planned_end: date | None
    by_status: dict[str, int]  # board cards (stories, tasks, sub-tasks) per column
    done: int
    total: int


class FinalizedListOut(BaseModel):
    list_no: int
    finalized_at: datetime
    superseded: bool


class TaskListOut(BaseModel):
    """List fields and summary describe the requested list; for board, the current list."""
    run_id: str
    list_name: TasksView = Field(serialization_alias="list")
    list_no: int
    source_versions: dict[str, int]
    specs_changed_since_tasks: bool
    schedule_overflow: bool
    overflow_working_days: int
    summary: TaskSummary
    tasks: list[TaskOut]  # depth-first: epic, its stories, their tasks, their sub-tasks
    lists: list[FinalizedListOut] | None = Field(default=None, exclude_if=lambda v: v is None)  # board only


class GenerateRequest(BaseModel):
    confirm: bool = False


class GenerateResponse(BaseModel):
    run_id: str
    status: str
    list_no: int


Title = Annotated[str, StringConstraints(min_length=1, max_length=300)]
Criterion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TaskPatch(BaseModel):
    """Draft card edit; only the fields sent change. Unknown fields (item_type, item_key, status…) → 422."""
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Annotated[str, Field(max_length=10_000)] | None = None
    type: TaskType | None = None
    persona: Annotated[str, Field(max_length=200)] | None = None
    narrative: str | None = None
    linked_br: Annotated[str, Field(max_length=32)] | None = None
    acceptance_criteria: Annotated[list[Criterion], Field(max_length=50)] | None = None
    spec_refs: list[str] | None = None
    depends_on: list[str] | None = None
    estimate: Annotated[float, Field(ge=0, le=MAX_ESTIMATE_POINTS), AfterValidator(round_points)] | None = None
    priority: Priority | None = None
    parent_id: str | None = None
    position: Annotated[int, Field(ge=0)] | None = None

    @model_validator(mode="after")
    def _required_not_null(self) -> "TaskPatch":
        for name in ("title", "acceptance_criteria", "spec_refs", "depends_on", "position"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class StatusPatch(BaseModel):
    status: BoardStatus


class DeletedCard(BaseModel):
    id: str
    item_key: str


class UnlinkedCard(BaseModel):
    id: str
    item_key: str
    title: str


class DeleteTaskOut(BaseModel):
    deleted: list[DeletedCard]
    unlinked: list[UnlinkedCard]


class SectionOut(BaseModel):
    id: str
    doc: str
    version: int
    heading: str
    level: int


class SectionsOut(BaseModel):
    source_versions: dict[str, int]
    sections: list[SectionOut]
