"""Request and response models for the project endpoints."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.runs import StepOut

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, Field(max_length=2000)]


class ProjectCreate(BaseModel):
    name: Name
    description: Description | None = None


class ProjectUpdate(BaseModel):
    """Only the fields sent are changed; description: null clears it."""
    name: Name | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def _name_not_null(self) -> "ProjectUpdate":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class LatestRunOut(BaseModel):
    run_id: str
    run_number: int
    status: str
    steps: list[StepOut]
    date_line: str


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str | None
    status: str
    run_count: int
    latest_run: LatestRunOut | None
    created_at: datetime
    updated_at: datetime


class AttentionCard(BaseModel):
    project_id: str
    project_name: str
    run_id: str
    run_number: int
    reason: str
    text: str


class ProjectListOut(BaseModel):
    projects: list[ProjectOut]
    needs_attention: list[AttentionCard]
