"""Output schema of the task extractor agent."""

from typing import Literal

from pydantic import BaseModel


class ExtractedItem(BaseModel):
    item_key: str                     # "EP-01" | "US-03" | "T-07" | "ST-12"
    item_type: Literal["epic", "story", "task", "subtask"]
    parent_key: str | None            # null for epics
    title: str
    description: str = ""
    type: str | None = None           # tasks/sub-tasks
    persona: str | None = None        # stories
    narrative: str | None = None      # stories
    linked_br: str | None = None      # stories
    acceptance_criteria: list[str] = []
    spec_refs: list[str] = []         # must be IDs from the provided section list
    depends_on_keys: list[str] = []   # item_keys of the same type
    estimate: float | None = None     # story points, only on items with no children
    priority: str | None = None


class TaskList(BaseModel):
    items: list[ExtractedItem]
