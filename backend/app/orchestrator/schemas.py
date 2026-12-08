from typing import Literal

from pydantic import BaseModel, field_validator

from app.judge.schemas import Assumption

TurnKind = Literal["question", "permission", "confirm_value", "conflict"]


class Question(BaseModel):
    """
    A single question from the grill-me agent, with a recommended answer.

    The agent walks the decision tree one branch at a time — each answer
    informs the next question. When all branches are resolved, done=True
    signals the orchestrator to stop asking and move on.
    """
    message: str = ""       # optional acknowledgment or context shown above the question
    question: str           # the question to show the user
    recommendation: str     # the AI's suggested answer; on a check turn, the value being checked
    topic: str = ""         # short unique label of the decision, e.g. "database"
    rationale: str = ""     # one-line reason for the recommendation
    turn_kind: TurnKind = "question"
    done: bool = False      # True when no more questions are needed
    is_final_check: bool = False  # True on the "anything else before I generate?" question

    @field_validator("message", "topic", "rationale", mode="before")
    @classmethod
    def _empty_text(cls, v):
        """Models sometimes write null, or the word "null"/"none", for an empty field.
        An empty topic then falls back to the question text in the grill loop."""
        if v is None or (isinstance(v, str) and v.strip().lower() in {"null", "none"}):
            return ""
        return v


class Correction(BaseModel):
    topic: str      # topic of the saved answer to change, copied from answers_so_far
    new_value: str


class NewInfo(BaseModel):
    topic: str      # short new label, e.g. "languages"
    value: str


class ReplyIntent(BaseModel):
    """What a user reply is trying to do. One reply can do several things at once."""
    answer_part: str | None = None        # a clear (or partial) answer to the question
    accepts_recommendation: bool = False  # "yes" / "ok"; on a check turn, accepts the checked value
    declines: bool = False                # a plain "no" to a permission or confirm check
    queries: list[str] = []               # questions about the spec or about the question
    corrections: list[Correction] = []    # changes to earlier saved answers
    needs_permission: bool = False        # "you decide" / "consider X": ask before saving
    out_of_scope: bool = False            # leave the current topic out of scope for now
    out_of_scope_topics: list[str] = []   # feedback only: topics to mark out of scope
    new_info: list[NewInfo] = []          # new requirements nobody asked about
    conflict: str = ""                    # names both values when the reply contradicts a saved answer
    stop_interview: bool = False          # "generate the specs now"
    answer_fit: Literal["ok", "unclear", "invalid"] = "ok"  # does answer_part fit the question
    fit_reason: str = ""                  # e.g. "a person's name, not a cloud provider"
    condition: str = ""                   # feedback only: the "if so" part
    condition_met: bool | None = None     # feedback only: true / false / None = cannot tell
    doc_edit: bool = False                # feedback only: asks to change the documents themselves

    @field_validator("conflict", "fit_reason", "condition", mode="before")
    @classmethod
    def _empty_text(cls, v):
        """Models sometimes write null, or the word "null"/"none", for an empty field.
        These fields are checked for truthiness, so turn all of them into ""."""
        if v is None or (isinstance(v, str) and v.strip().lower() in {"null", "none"}):
            return ""
        return v

    @field_validator("answer_part", mode="before")
    @classmethod
    def _empty_answer(cls, v):
        """The word "null" is no answer. "none" is kept: it can be a real answer."""
        if isinstance(v, str) and v.strip().lower() == "null":
            return None
        return v


class ExecutionStage(BaseModel):
    parallel: list[str]  # agents in this stage run in parallel; stages run sequentially


class Requirements(BaseModel):
    goal: str
    constraints: str = ""
    context: str = ""
    execution_plan: list[ExecutionStage] = []


class ProjectContext(BaseModel):
    """Accumulates assumptions across stages so later agents stay consistent
    with concrete choices earlier agents already made."""
    assumptions: list[Assumption] = []
