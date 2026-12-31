import asyncio
import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from sqlalchemy import select
from google.adk.agents import LlmAgent
from google.adk.workflow import Workflow, node
from google.genai import types as genai_types

from app.core.constants import HOURS_PER_DAY, MAX_JUDGE_RETRIES
from app.core.llm import build_model, supports_images, supports_pdf
from app.core.logging_config import get_logger, bind_request_context
from app.core.parsing import run_agent_with_schema_retry
from app.core.user_errors import may_be_caused_by_files
from app.judge.judge import judge_agent
from app.judge.schemas import JudgeVerdict
from app.orchestrator.hitl import GetInput
from app.orchestrator.planner import (
    AGENT_FILENAMES, AGENT_REGISTRY, AGENT_OUTPUT_MAP, resolve_agents, upstream_agents,
)
from app.orchestrator.router import failed_agents
from app.orchestrator.schemas import ProjectContext, Question, ReplyIntent, Requirements
from app.db.models import Run
from app.db.session import session_scope
from app.repositories import run_documents, runs
from app.schemas.messages import make_answer_entry, make_output_entry, make_question_entry, make_reply_entry
from app.services.document_checks import syntax_problems
from app.services.scheduler import working_days_between
from app.services.storage import build_storage_key, get_storage
from app.services.uploads import PDF_MIME, ChangeFilesUnread, UploadsUnreadable, is_optional, pdf_text

logger = get_logger(__name__)

# Sent with source_request and saved_answers to every agent and the judge.
SOURCE_NOTE = (
    "source_request is what the user wrote or uploaded, word for word. saved_answers are the "
    "user's latest interview answers. Each answer's question is the AI's wording and gives "
    "context only: the user's decision is the answer. Options or recommendations in a question "
    "that the answer does not choose are not requirements. The other fields summarise both. "
    "Precedence, highest first: saved_answers, then source_request, then the summary. status "
    "'out_of_scope' means the user left that topic out."
    " Lines in the summary that start with 'Assumption:' were inferred, not stated by the "
    "user. Follow them as defaults, and present them as assumptions, not as user requirements."
    " An answer with status 'assumption_confirmed' is a value the user approved: treat it as "
    "the user's decision, not as an assumption."
)

# The reply when the user says No to the regenerate check.
NOTHING_CHANGED = "OK, nothing changed. Tell me what you'd like to change."

# A change round's agent input: the JSON, then the current document as raw text.
EXISTING_DOCUMENT_HEADER = "existing_document (the current version, raw Markdown):"
EXISTING_DOCUMENT_START = "<<<EXISTING_DOCUMENT"
EXISTING_DOCUMENT_END = "EXISTING_DOCUMENT>>>"
CHANGE_ROUND_INSTRUCTION = (
    "You are updating an existing document based on user feedback. existing_document is given "
    "after the JSON, between the markers. Read feedback_context carefully to understand what "
    "specifically needs to change. Apply only those changes and preserve all sections that do not "
    "need modification.\n\n"
    "A change may make something in existing_document no longer fit. Remove or replace it only "
    "then, and add an `Assumption:` line in the document that names what you removed or replaced "
    "and why. Keep everything else, including list values the change does not mention. "
    "`Assumption:` lines in existing_document that report an earlier removal are one-time "
    "notices: drop them."
)


# ── Agent definitions ─────────────────────────────────────────────────────────

_prompt = yaml.safe_load((Path(__file__).parent / "prompt.yaml").read_text())

answer_intent_agent = LlmAgent(
    name="answer_intent",
    model=build_model(),
    description=_prompt["answer_intent"]["description"],
    instruction=_prompt["answer_intent"]["system_prompt"],
    output_schema=ReplyIntent,
)

pick_my_brain_agent = LlmAgent(
    name="pick_my_brain",
    model=build_model(),
    description=_prompt["pick_my_brain"]["description"],
    instruction=_prompt["pick_my_brain"]["system_prompt"],
    output_schema=Question,
)

requirements_builder_agent = LlmAgent(
    name="requirements_builder",
    model=build_model(),
    description=_prompt["requirements_builder"]["description"],
    instruction=_prompt["requirements_builder"]["system_prompt"],
    output_schema=Requirements,
)

doc_reader_agent = LlmAgent(
    name="doc_reader",
    model=build_model(),
    description=_prompt["doc_reader"]["description"],
    instruction=_prompt["doc_reader"]["system_prompt"],
)

# ── Utilities ─────────────────────────────────────────────────────────────────

def _user_words(state) -> dict:
    """The user's own request and latest answers, with the note on how to use them;
    empty for runs created before they were stored."""
    source = state.get("source_request", "")
    answers = json.loads(state.get("saved_answers") or "[]")
    if not (source or answers):
        return {}
    return {"source_request": source, "saved_answers": answers, "source_note": SOURCE_NOTE}


def _run_hash(node_input: str) -> str:
    """Stable 8-char hash of the round's input (stage number and node_input)."""
    return hashlib.md5(node_input.encode()).hexdigest()[:8]



async def _restore_file_parts(entries: list[dict]) -> tuple[list[genai_types.Part], list[str], list[str]]:
    """Load the uploaded files listed in `entries` (StoredUploads.file_keys) from storage.
    Returns the parts for doc_reader, the names of the files in them, and the text of PDFs the
    model can't read. Images stored before entries had `standalone` are skipped when the model
    isn't known to read them, as when their run started."""
    if not entries:
        return [], [], []
    parts: list[genai_types.Part] = []
    names: list[str] = []
    pdf_texts: list[str] = []
    skipped_images: list[str] = []
    read_pdf, read_images = supports_pdf(), supports_images()
    storage = await get_storage()
    for entry in entries:
        if "text" in entry:
            parts.append(genai_types.Part(text=entry["text"]))
            continue
        if storage is None:
            raise RuntimeError("Document storage is not configured.")
        mime_type = entry["mime_type"]
        if mime_type.startswith("image/") and not read_images and "standalone" not in entry:
            skipped_images.append(entry["key"].rsplit("/", 1)[-1])
            continue
        data = await storage.read(entry["key"])
        if mime_type == PDF_MIME and not read_pdf:
            pdf_texts.append(await asyncio.to_thread(pdf_text, data))
            continue
        parts.append(genai_types.Part(inline_data=genai_types.Blob(mime_type=mime_type, data=data)))
        names.append(entry.get("name") or entry["key"].rsplit("/", 1)[-1])
    if skipped_images:
        logger.warning("orchestrator.images_skipped", reason="model can't read images", files=skipped_images)
    logger.debug(
        "orchestrator.file_parts_restored",
        count=len(parts),
        pdfs_as_text=len(pdf_texts),
        mime_types=[e["mime_type"] for e in entries if "key" in e],
    )
    return parts, names, pdf_texts


async def _read_documents(ctx, entries: list[dict]) -> str:
    """The text of the round's PDFs and pictures. Raises UploadsUnreadable when the model returns
    nothing or fails in a way the files may have caused, so no document is written without them."""
    parts, names, texts = await _restore_file_parts(entries)
    if not names:
        return "\n\n".join(texts)

    logger.info("orchestrator.doc_reader.start", binary_file_count=len(names))
    t_doc = time.perf_counter()
    reader_input = genai_types.Content(
        role="user",
        # Binaries plus their label parts, in upload order.
        parts=[genai_types.Part(text="Extract all text from the attached file(s)."), *parts],
    )
    try:
        extracted = str(await ctx.run_node(doc_reader_agent, reader_input) or "").strip()
    except Exception as exc:
        if may_be_caused_by_files(exc):
            raise UploadsUnreadable(names) from exc
        raise
    if not extracted:
        raise UploadsUnreadable(names)
    logger.info(
        "orchestrator.doc_reader.done",
        elapsed_ms=round((time.perf_counter() - t_doc) * 1000, 1),
        extracted_chars=len(extracted),
    )
    return "\n\n".join([*texts, extracted])


async def _read_uploads(ctx, session_id: str, entries: list[dict]) -> str:
    """_read_documents, falling back to the documents' own text when the model can't take their
    pictures; the chat then says they weren't read. Both attempts are in one node, as in
    _run_structured, so a replay doesn't send refused pictures again."""
    skippable = [entry for entry in entries if is_optional(entry)]
    if not skippable:
        return await _read_documents(ctx, entries)

    @node(name="uploads_reader", rerun_on_resume=True)
    async def attempt(ctx, node_input):
        try:
            return await _read_documents(ctx, entries)
        except UploadsUnreadable as exc:
            logger.warning("orchestrator.document_images_unread", session_id=session_id, error=str(exc.__cause__ or exc))
        text = await _read_documents(ctx, [entry for entry in entries if not is_optional(entry)])
        names = list(dict.fromkeys(entry["name"] for entry in skippable if "key" in entry))
        await runs.set_unread_images(session_id, names)
        return text

    return await ctx.run_node(attempt, "")


def _get_session_id_from_ctx(ctx) -> str | None:
    """Extract the ADK session ID from the workflow context."""
    for getter in [
        lambda c: c.invocation_context.session.id,
        lambda c: c.session.id,
    ]:
        try:
            val = getter(ctx)
            if val:
                return str(val)
        except AttributeError:
            pass
    logger.warning("orchestrator.session_id_not_found_in_ctx")
    return None


def _get_user_id_from_ctx(ctx) -> str | None:
    """Extract the ADK user_id (the run owner's email) from the workflow context."""
    for getter in [
        lambda c: c.invocation_context.session.user_id,
        lambda c: c.session.user_id,
    ]:
        try:
            val = getter(ctx)
            if val:
                return str(val)
        except AttributeError:
            pass
    logger.warning("orchestrator.user_id_not_found_in_ctx")
    return None


async def _save_document_version(
    owner_email: str | None, session_id: str | None, name: str, session_key: str, content: str
) -> str:
    """Write the agent output as the next version (v1, v2…) and record it in run_documents
    with the run's current stage. Returns the storage key. Failures are logged and re-raised
    so the run fails visibly."""
    storage = await get_storage()
    filename = AGENT_FILENAMES.get(name, f"{name}.md")
    try:
        if storage is None:
            raise RuntimeError("Document storage is not configured.")
        if not (owner_email and session_id):
            raise RuntimeError("Run owner or session ID missing from the workflow context.")
        async with session_scope() as db:
            # Read on every write: a feedback request changes current_stage_no.
            run = await db.get(Run, session_id)
            version = await run_documents.next_version(db, session_id, session_key)
            key = build_storage_key(owner_email, run.project_id, session_id, "documents", f"v{version}", filename)
            await storage.write(key, content.encode(), "text/markdown; charset=utf-8")
            await run_documents.add(db, session_id, session_key, version, key, stage_no=run.current_stage_no)
    except Exception as exc:
        logger.error(
            "orchestrator.agent.document_save_failed",
            agent=name,
            session_id=session_id,
            filename=filename,
            error=str(exc),
            exc_info=True,
        )
        raise
    logger.info(
        "orchestrator.agent.document_saved",
        agent=name,
        session_id=session_id,
        version=version,
        storage_key=key,
        bytes=len(content.encode()),
    )
    return key


async def _current_stage_no(session_id: str) -> int:
    async with session_scope() as db:
        return await db.scalar(select(Run.current_stage_no).where(Run.session_id == session_id))


async def _delivery(session_id: str) -> dict:
    """The run's delivery window and point value, for the project_management agent's input."""
    async with session_scope() as db:
        run = await runs.get(db, session_id)
    return {
        "start_date": run.start_date.isoformat(),
        "target_end_date": run.target_end_date.isoformat(),
        "working_days": working_days_between(run.start_date, run.target_end_date),
        "hours_per_point": run.hours_per_point,
        "hours_per_day": HOURS_PER_DAY,
    }


async def _write_output_entry(session_id: str) -> None:
    """The output chat entry: the latest version of each document written in this stage."""
    stage_no = await _current_stage_no(session_id)
    async with session_scope() as db:
        docs = await run_documents.latest_in_stage(db, session_id, stage_no)
    doc_names = {session_key: name for name, (_, session_key) in AGENT_OUTPUT_MAP.items()}
    documents = [{"doc": doc_names[d.session_key], "version": d.version} for d in docs if d.session_key in doc_names]
    if documents:
        await runs.append_message(session_id, make_output_entry(stage_no, documents))


async def _run_structured(ctx, agent, agent_input: str, schema_cls):
    """Run `agent` with run_agent_with_schema_retry inside one workflow node. ADK reruns a
    failed node on resume, so a failed first attempt must not be its own node: the wrapper
    records only the valid result, which a replay fast-forwards without calling the model."""
    @node(name=f"{agent.name}_structured", rerun_on_resume=True)
    async def attempt(ctx, node_input):
        result = await run_agent_with_schema_retry(lambda text: ctx.run_node(agent, text), node_input, schema_cls)
        return result.model_dump()

    return schema_cls.model_validate(await ctx.run_node(attempt, agent_input))


# ── Grill state ───────────────────────────────────────────────────────────────

def _load_answers(raw: str | None) -> list[dict]:
    """Saved answers from JSON. Answers saved before topics existed get the question
    text as topic and status "answered"."""
    if not raw:
        return []
    return [
        {
            "topic": a.get("topic") or a.get("question", ""),
            "question": a.get("question", ""),
            "answer": a.get("answer", ""),
            "status": a.get("status") or "answered",
        }
        for a in json.loads(raw)
    ]


def _answer_set(answers: list[dict]) -> set[tuple[str, str, str]]:
    """Saved answers compared by topic, answer and status, order ignored."""
    return {(a["topic"], a["answer"], a["status"]) for a in answers}


def final_check_outcome(intent: ReplyIntent) -> Literal["yes", "continue", "ask_again", "no"]:
    """What a reply to the final check means: generate, keep going, ask again, or No."""
    if intent.answer_fit in ("invalid", "unclear"):
        return "ask_again"
    if intent.corrections or intent.new_info or intent.queries:
        return "continue"
    if intent.accepts_recommendation or intent.stop_interview:
        return "yes"
    return "no"


def round_changes(previous: list[dict], current: list[dict]) -> list[dict]:
    """The topics whose answer or status differs from `previous`, with the value before and after."""
    before = {a["topic"]: a for a in previous}
    changes = []
    for a in current:
        old = before.get(a["topic"])
        if old and (old["answer"], old["status"]) == (a["answer"], a["status"]):
            continue
        changes.append({
            "topic": a["topic"], "before": old["answer"] if old else "", "after": a["answer"], "status": a["status"],
        })
    return changes


def _change_line(change: dict) -> str:
    """One line of the regenerate check's summary."""
    if change["status"] == "out_of_scope":
        return f"- {change['topic']}: left out"
    if not change["before"]:
        return f"- {change['topic']}: added: {change['after']}"
    return f"- {change['topic']}: {change['before']} → {change['after']}"


def _with_existing_document(payload: str, document: str) -> str:
    """An agent input: the JSON payload, then the current document as raw text between markers."""
    return (
        f"{payload}\n\n{EXISTING_DOCUMENT_HEADER}\n{EXISTING_DOCUMENT_START}\n"
        f"{document}\n{EXISTING_DOCUMENT_END}"
    )


def _intent_answers(answers: list[dict]) -> list[dict]:
    """The saved answers as answer_intent sees them."""
    return [{"topic": a["topic"], "answer": a["answer"], "status": a["status"]} for a in answers]


@dataclass
class _GrillState:
    """Saved answers plus what the next pick_my_brain call must know.

    The fields from `notes` to `pending_change` go to one pick_my_brain call and are then
    cleared. `current_question`, `open_check` and `invalid_counts` are kept across turns.
    Everything here is derived from model results, so a replay rebuilds the same state.
    """
    answers: list[dict]
    notes: list[str] = field(default_factory=list)
    user_queries: list[str] = field(default_factory=list)
    conflict: str = ""
    pending_assumption: str = ""
    unclear_value: dict | None = None
    invalid_reply: str = ""
    pending_change: dict | None = None
    nothing_to_act_on: dict | None = None  # feedback that asks nothing and changes nothing
    current_question: dict | None = None  # the open question whose topic has nothing saved yet
    open_check: dict | None = None        # a check turn still waiting for a real reply
    invalid_counts: dict[str, int] = field(default_factory=dict)
    is_feedback: bool = False
    start_answers: list[dict] = field(default_factory=list)  # a change round's answers before the round
    doc_edit_request: str = ""            # the feedback text, when it edits the documents or brings files
    confirmed: bool = False               # the user said Yes (or a stop word): generate
    declined_round: bool = False          # change round: No to the final check, nothing changes
    final_check_declined: bool = False    # first round: No to the last final check; for one call

    def brain_input(self, original_request: str, assumptions: list[dict]) -> str:
        """The pick_my_brain input; empty values are left out."""
        open_topic = (self.open_check or self.current_question or {}).get("topic")
        extra = {
            "project_assumptions": assumptions,
            "notes": self.notes,
            "user_queries": self.user_queries,
            "conflict": self.conflict,
            "pending_assumption": self.pending_assumption,
            "unclear_value": self.unclear_value,
            "invalid_reply": self.invalid_reply,
            "offer_way_out": self.invalid_counts.get(open_topic, 0) >= 2,
            "current_question": self.current_question,
            "open_check": self.open_check,
            "pending_change": self.pending_change,
            "nothing_to_act_on": self.nothing_to_act_on,
            "round_changes": round_changes(self.start_answers, self.answers) if self.is_feedback else [],
            "doc_edit_request": self.doc_edit_request,
            "final_check_declined": self.final_check_declined,
        }
        return json.dumps({
            "original_request": original_request,
            "answers_so_far": self.answers,
            **{k: v for k, v in extra.items() if v},
        })

    def clear_turn(self) -> None:
        """Clear the values meant for one pick_my_brain call."""
        self.notes, self.user_queries = [], []
        self.conflict = self.pending_assumption = self.invalid_reply = ""
        self.unclear_value = self.pending_change = self.nothing_to_act_on = None
        self.final_check_declined = False

    def final_check(self, leftover: str) -> Question:
        """The Yes/No check the code asks when the interview would end without a Yes.
        `leftover` (the closing reply it replaces) goes first in its message."""
        if self.is_feedback:
            lines = [_change_line(c) for c in round_changes(self.start_answers, self.answers)]
            if self.doc_edit_request:
                lines.append(f"- Document edit: {self.doc_edit_request}")
            summary, question = "\n".join(lines), "Regenerate the documents now?"
        else:
            summary, question = "Ready to generate the documents.", "Generate the documents now?"
        return Question(
            message="\n\n".join(filter(None, [leftover, summary])),
            question=question,
            recommendation="Yes",
            topic="final_check",
            turn_kind="question",
            is_final_check=True,
        )

    def save(self, saved: list[dict], topic: str, value: str, status: str, question: str | None = None) -> None:
        """Save value under topic (an answer with the same topic is replaced in place) and add its echo."""
        existing = next((i for i, a in enumerate(self.answers) if a["topic"] == topic), None)
        if question is None:
            question = self.answers[existing]["question"] if existing is not None else ""
        entry = {"topic": topic, "question": question, "answer": value, "status": status}
        if existing is None:
            self.answers.append(entry)
        else:
            self.answers[existing] = entry
        saved.append({"topic": topic, "value": value, "status": status})
        self.invalid_counts.pop(topic, None)
        self.notes.append(
            f"Noted: {topic} is out of scope for now." if status == "out_of_scope" else f"Noted: {topic} = {value}."
        )

    def apply_reply(self, asked: Question, reply: str, intent: ReplyIntent) -> tuple[list[dict], str | None, bool]:
        """Act on a classified reply to `asked`. Returns what was saved, why nothing was
        saved (if so) and whether the interview ends."""
        topic = asked.topic
        is_check = asked.turn_kind != "question"
        held_back = intent.answer_fit != "ok"
        saved: list[dict] = []
        reason: str | None = None
        declined = leave = False

        outcome = final_check_outcome(intent) if asked.is_final_check else None
        if outcome == "ask_again":
            # Nothing from a reply with no meaning is saved, not even a change it carries.
            self.invalid_reply = intent.fit_reason or "The reply does not answer the question."
            self.invalid_counts[topic] = self.invalid_counts.get(topic, 0) + 1
            self.open_check = None
            self.current_question = {"question": asked.question, "topic": topic, "recommendation": asked.recommendation}
            return saved, intent.answer_fit, False

        if intent.answer_fit == "invalid":
            self.invalid_reply = intent.fit_reason or "The reply does not answer the question."
            self.invalid_counts[topic] = self.invalid_counts.get(topic, 0) + 1
            reason = "invalid"
        elif intent.answer_fit == "unclear":
            self.unclear_value = {"value": intent.answer_part or reply, "fit_reason": intent.fit_reason}
            reason = "unclear"

        for c in intent.corrections:
            self.save(saved, c.topic, c.new_value, "answered")

        has_conflict = bool(intent.conflict) and asked.turn_kind != "conflict"
        if has_conflict:
            self.conflict = intent.conflict
            reason = reason or "conflict"
        if intent.queries:
            self.user_queries.extend(intent.queries)
            reason = reason or "question"

        can_answer = not held_back and not has_conflict
        if is_check:
            # A check decides an earlier question's topic: keep that question's text.
            question = None if any(a["topic"] == topic for a in self.answers) else asked.question
            if self.current_question and self.current_question["topic"] == topic:
                question = self.current_question["question"]
            if intent.out_of_scope and not held_back:
                self.save(saved, topic, "", "out_of_scope", question)
            elif can_answer and intent.accepts_recommendation:
                status = "assumption_confirmed" if asked.turn_kind == "permission" else "answered"
                self.save(saved, topic, asked.recommendation, status, question)
            elif can_answer and intent.answer_part:
                self.save(saved, topic, intent.answer_part, "answered", question)
            elif can_answer and intent.declines and asked.turn_kind != "conflict":
                declined = True
                reason = reason or "declined"
            elif intent.needs_permission:
                self.pending_assumption = reply
                reason = reason or "awaiting_permission"
        elif intent.needs_permission:
            self.pending_assumption = reply
            reason = reason or "awaiting_permission"
        elif intent.out_of_scope and not held_back and not asked.is_final_check:
            self.save(saved, topic, "", "out_of_scope", asked.question)
        elif can_answer and not asked.is_final_check:
            if intent.accepts_recommendation:
                self.save(saved, topic, asked.recommendation, "answered", asked.question)
            elif intent.answer_part:
                self.save(saved, topic, intent.answer_part, "answered", asked.question)

        for item in intent.new_info:
            self.save(saved, item.topic, item.value, "answered", question="")

        topic_saved = any(s["topic"] == topic for s in saved)
        if intent.stop_interview:
            leave = self.confirmed = True
            known = any(a["topic"] == topic for a in self.answers)
            if not asked.is_final_check and not held_back and not topic_saved and not known:
                self.save(saved, topic, "", "out_of_scope", asked.question)
                topic_saved = True
        if outcome == "yes":
            leave = self.confirmed = True
        elif outcome == "no" and self.is_feedback:
            leave = self.declined_round = True
        elif outcome == "no":
            self.final_check_declined = True

        if is_check:
            real_reply = topic_saved or declined or intent.stop_interview
            self.open_check = None if real_reply else {
                "turn_kind": asked.turn_kind, "question": asked.question,
                "recommendation": asked.recommendation, "topic": topic,
            }
        else:
            self.open_check = None
            self.current_question = None if topic_saved else {
                "question": asked.question, "topic": topic, "recommendation": asked.recommendation,
            }
        if self.current_question and any(s["topic"] == self.current_question["topic"] for s in saved):
            self.current_question = None
        if declined and self.current_question is None:
            leave = True
        return saved, reason, leave

    def apply_feedback(self, intent: ReplyIntent, feedback: str, has_files: bool) -> bool:
        """Act on the feedback check before the grill. False when there is nothing to act on;
        pick_my_brain then just replies to the message."""
        changes = bool(intent.corrections or intent.new_info or intent.out_of_scope_topics)
        if intent.answer_fit == "invalid" or not (
            changes or intent.queries or intent.needs_permission or intent.doc_edit or has_files
        ):
            self.nothing_to_act_on = {"feedback": feedback, "has_meaning": intent.answer_fit != "invalid"}
            return False

        if changes and intent.condition and intent.condition_met is not True:
            if intent.condition_met is False:
                self.notes.append(f'Nothing changed: "{intent.condition}" is not the case.')
            elif intent.corrections or intent.new_info:
                first = intent.corrections[0] if intent.corrections else intent.new_info[0]
                self.pending_change = {
                    "topic": first.topic,
                    "value": first.new_value if intent.corrections else first.value,
                    "condition": intent.condition,
                }
            else:
                self.user_queries.append(intent.condition)
            changes = False

        if changes:
            saved: list[dict] = []
            for c in intent.corrections:
                self.save(saved, c.topic, c.new_value, "answered")
            for item in intent.new_info:
                self.save(saved, item.topic, item.value, "answered", question="")
            for topic in intent.out_of_scope_topics:
                self.save(saved, topic, "", "out_of_scope")
        self.user_queries.extend(intent.queries)
        if intent.needs_permission:
            self.pending_assumption = feedback
        return True


# ── Main workflow node ────────────────────────────────────────────────────────

@node(rerun_on_resume=True)
async def orchestrator_workflow(ctx, node_input):
    """
    Main workflow:
      1. Grill    — ask one question at a time (HITL) until done
      2. Build    — requirements_builder produces a dynamic execution_plan (cached)
      3. Dispatch — execute plan stage-by-stage; agents within a stage run in parallel (cached)
      4. Judge    — rerun only failed agents until all pass

    rerun_on_resume=True means the entire function re-runs from the top on every HITL
    resume. ADK fast-forwards the ctx.run_node calls it has already recorded, but
    only if they are called again in the same order — so the grill and doc_reader
    always call ctx.run_node, and chat writes in the grill skip entries that exist.
    Requirements and agent outputs run after the last pause and keep their caches.

    node_input has NO str type hint so ADK passes Content objects as-is instead of
    auto-converting and dropping binary inline_data parts (PDFs, images).
    """
    _session_id: str | None = None  # resolved below; declared early for except blocks

    try:
        # ── EXTRACT TEXT AND BINARY PARTS FROM node_input ────────────────────
        if hasattr(node_input, "parts"):
            _content_obj = node_input
            _text_parts = [p.text for p in _content_obj.parts if p.text]
            node_input = "\n".join(filter(None, _text_parts))
        elif not isinstance(node_input, str):
            node_input = str(node_input) if node_input is not None else ""

        _session_id = _get_session_id_from_ctx(ctx)
        owner_email = _get_user_id_from_ctx(ctx)

        # Bind session_id so all log records from this point carry it automatically.
        if _session_id:
            bind_request_context(session_id=_session_id)

        logger.info(
            "orchestrator.workflow.enter",
            session_id=_session_id,
            node_input_chars=len(node_input),
            node_input_preview=node_input[:120],
            state_keys=list(ctx.state.to_dict().keys()),
        )

        is_feedback = "requirements_json" in ctx.state

        # ── 0. DOCUMENT PRE-EXTRACTION ────────────────────────────────────────
        file_keys = ctx.state.get("_feedback_file_keys" if is_feedback else "_uploaded_file_keys")
        try:
            doc_content = await _read_uploads(ctx, _session_id, file_keys or [])
        except Exception as exc:
            if not is_feedback:
                raise
            raise ChangeFilesUnread from exc

        if doc_content:
            logger.debug(
                "orchestrator.doc_content_available",
                session_id=_session_id,
                chars=len(doc_content),
            )

        # The stage number makes the same feedback text in two rounds a different round.
        stage_no = await _current_stage_no(_session_id)
        rh = _run_hash(f"{stage_no}\n{node_input}")

        # On the FIRST entry of a new feedback round, clear the stale verdict so
        # GET /status doesn't immediately short-circuit to "completed" using the
        # previous run's data before the new agents have finished.
        if is_feedback:
            cleared_key = f"_feedback_cleared_{rh}"
            if cleared_key not in ctx.state:
                ctx.state[cleared_key] = "1"
                ctx.state["_verdict"] = ""  # falsy → status endpoint won't short-circuit

        effective_input = node_input
        if doc_content and is_feedback:
            effective_input = f"{node_input}\n\nUPLOADED DOCUMENT CONTENT:\n{doc_content}"
        elif doc_content:
            effective_input = (
                f"UPLOADED DOCUMENT CONTENT:\n{doc_content}\n\n"
                f"USER MESSAGE: {node_input}"
            )

        # The first round's input is the user's own requirements. Feedback rounds
        # carry only the feedback text, so they must not replace it.
        if not is_feedback:
            codebase = ctx.state.get("codebase_content", "")
            source = effective_input
            if codebase:
                # The code reaches only some agents, through {codebase_content?}.
                source = source.replace(f"EXISTING CODEBASE CONTENT:\n{codebase}", "").strip()
            ctx.state["source_request"] = source

        # Seed collected from existing session state.
        collected: dict[str, str] = {}
        for _, session_key in AGENT_OUTPUT_MAP.values():
            val = ctx.state.get(session_key)
            if val:
                collected[session_key] = val

        # NOTE: uploaded file binaries are intentionally NOT re-attached to
        # downstream agents. doc_reader already extracted the document text into
        # _doc_content, which flows into effective_input → requirements_json.
        # Re-attaching the raw PDF would double the input tokens of every call
        # and was the main driver of 429 RESOURCE_EXHAUSTED quota errors.

        # ── 1. GRILL ─────────────────────────────────────────────────────────
        previous_answers: list[dict] = []
        # Every resume replays this round from the top, so it must start from the same
        # answers each time. _completed_answers is overwritten with this round's answers
        # before __AGENTS_STARTING__, so read it only on the round's first entry.
        base_key = f"_feedback_base_answers_{rh}"
        if is_feedback and base_key not in ctx.state and "_completed_answers" in ctx.state:
            ctx.state[base_key] = ctx.state["_completed_answers"]
        if is_feedback and base_key in ctx.state:
            try:
                # Keep ALL previous answers, including the scope answer ("HLD only"), so the
                # requirements_builder keeps the original execution plan scope.
                previous_answers = _load_answers(ctx.state[base_key])
            except Exception as exc:
                logger.warning(
                    "orchestrator.grill.completed_answers_parse_failed",
                    session_id=_session_id,
                    error=str(exc),
                    exc_info=True,
                )

        grill = _GrillState(
            answers=[dict(a) for a in previous_answers], is_feedback=is_feedback, start_answers=previous_answers,
        )
        assumptions = (
            [a.model_dump() for a in ProjectContext.model_validate_json(ctx.state["_project_context"]).assumptions]
            if "_project_context" in ctx.state else []
        )
        # Entries written this round, per kind. Replays reach the same writes again;
        # nth_in_stage keeps each to one entry.
        written = {"question": 0, "answer": 0, "reply": 0}

        async def write_entry(entry: dict) -> None:
            """Append a chat entry of this round once, even when the round is replayed."""
            await runs.append_message(_session_id, entry, nth_in_stage=written[entry["kind"]])
            written[entry["kind"]] += 1

        logger.info(
            "orchestrator.grill.start",
            session_id=_session_id,
            is_feedback=is_feedback,
            pre_filled_answers=len(previous_answers),
            run_hash=rh,
        )

        # Feedback is checked first: questions are answered without a rebuild, and
        # changes are applied to the saved answers the requirements_builder reads.
        doc_edit = has_files = False
        if is_feedback:
            feedback_text = ctx.state.get("_feedback_raw") or node_input
            has_files = bool(ctx.state.get("_feedback_has_files"))
            check = await _run_structured(ctx, answer_intent_agent, json.dumps({
                "question": "",
                "recommendation": "",
                "turn_kind": "question",
                "is_final_check": False,
                "answer": feedback_text,
                "answers_so_far": _intent_answers(grill.answers),
                "project_assumptions": assumptions,
            }), ReplyIntent)
            logger.info(
                "orchestrator.feedback.checked",
                session_id=_session_id,
                run_hash=rh,
                intent=check.model_dump(exclude_defaults=True),
            )
            # Nothing to act on: pick_my_brain only replies, and nothing is rebuilt.
            doc_edit = grill.apply_feedback(check, feedback_text, has_files) and check.doc_edit
            if doc_edit or has_files:
                grill.doc_edit_request = feedback_text

        def needs_check() -> bool:
            """The interview would end without a Yes while there is something to generate."""
            if grill.confirmed or grill.declined_round:
                return False
            return not is_feedback or doc_edit or has_files or _answer_set(grill.answers) != _answer_set(previous_answers)

        pause_no = 0  # counts every pause, so a turn that saves nothing never reuses a pause name
        fallback: Question | None = None
        t_grill = time.perf_counter()
        while True:
            if fallback is not None:
                asked, fallback = fallback, None
                logger.info("orchestrator.grill.final_check_fallback", session_id=_session_id, run_hash=rh)
            else:
                # Always call run_node (no cache): on replay ADK returns the recorded
                # reply, and skipping the call would break its replay order.
                brain_input = grill.brain_input(effective_input, assumptions)
                notes_for_call = grill.notes
                grill.clear_turn()
                t_grill = time.perf_counter()
                try:
                    asked = await _run_structured(ctx, pick_my_brain_agent, brain_input, Question)
                except Exception as exc:
                    logger.error(
                        "orchestrator.grill.pick_my_brain_failed",
                        session_id=_session_id,
                        pause_no=pause_no,
                        elapsed_ms=round((time.perf_counter() - t_grill) * 1000, 1),
                        error=str(exc),
                        exc_info=True,
                    )
                    raise

                if asked.done:
                    logger.info("orchestrator.grill.done", session_id=_session_id, pauses=pause_no, run_hash=rh)
                    leftover = asked.message or "\n".join(notes_for_call)
                    if not needs_check():
                        break
                    fallback = grill.final_check(leftover)
                    continue

            asked.topic = asked.topic or asked.question
            logger.info(
                "orchestrator.grill.question_asked",
                session_id=_session_id,
                pause_no=pause_no,
                run_hash=rh,
                elapsed_ms=round((time.perf_counter() - t_grill) * 1000, 1),
                topic=asked.topic,
                turn_kind=asked.turn_kind,
                question_preview=asked.question[:100],
            )
            await write_entry(make_question_entry(
                stage_no, asked.message, asked.question, asked.recommendation, asked.is_final_check, asked.turn_kind,
            ))

            question_text = (
                (f"{asked.message}\n\n" if asked.message else "")
                + f"{asked.question}\n\n"
                + f"💡 Recommendation: {asked.recommendation}"
            )
            answer = await ctx.run_node(GetInput(question=question_text, name=f"q_{rh}_{pause_no}"))
            pause_no += 1
            answer_str = str(answer) if answer is not None else ""

            intent_payload = json.dumps({
                "question": asked.question,
                "recommendation": asked.recommendation,
                "turn_kind": asked.turn_kind,
                "is_final_check": asked.is_final_check,
                "answer": answer_str,
                "answers_so_far": _intent_answers(grill.answers),
            })
            try:
                intent = await _run_structured(ctx, answer_intent_agent, intent_payload, ReplyIntent)
            except Exception as exc:
                logger.error(
                    "orchestrator.grill.intent_classification_failed",
                    session_id=_session_id,
                    pause_no=pause_no,
                    answer_preview=answer_str[:80],
                    error=str(exc),
                    exc_info=True,
                )
                raise

            saved, reason, leave = grill.apply_reply(asked, answer_str, intent)
            logger.debug(
                "orchestrator.grill.reply_handled",
                session_id=_session_id,
                pause_no=pause_no,
                intent=intent.model_dump(exclude_defaults=True),
                saved=saved,
                not_saved_reason=reason,
                leave=leave,
            )
            await write_entry(make_answer_entry(
                stage_no, answer_str, saved, not_saved_reason=reason, stopped_questions=intent.stop_interview,
            ))
            if leave:
                leftover = "\n".join(grill.notes)
                if not needs_check():
                    logger.info("orchestrator.grill.ended_by_reply", session_id=_session_id, pauses=pause_no, run_hash=rh)
                    break
                grill.notes = []  # shown in the check's message
                fallback = grill.final_check(leftover)

        if grill.declined_round:
            # Nothing was saved yet; the next round starts from the round's starting answers.
            grill.answers = [dict(a) for a in previous_answers]
            await write_entry(make_reply_entry(stage_no, NOTHING_CHANGED))
            logger.info("orchestrator.feedback.declined", session_id=_session_id, run_hash=rh)
            return collected

        # The last "Noted" lines (or the answer to a feedback question) would be lost
        # without a next question to show them.
        if leftover:
            await write_entry(make_reply_entry(stage_no, leftover))

        answers = grill.answers
        if is_feedback and not (doc_edit or has_files or _answer_set(answers) != _answer_set(previous_answers)):
            logger.info("orchestrator.feedback.no_rebuild", session_id=_session_id, run_hash=rh)
            return collected

        ctx.state["_completed_answers"] = json.dumps(answers)
        # The user's latest answers. Unlike source_request this changes every round,
        # because feedback can correct answers. The question is kept as context, because
        # a short answer ("no", "only managers") means nothing without it.
        ctx.state["saved_answers"] = json.dumps(
            [{"topic": a["topic"], "question": a.get("question", ""), "answer": a["answer"],
              "status": a["status"], "added_by_user": not a.get("question")} for a in answers]
        )

        await ctx.run_node(GetInput(question="__AGENTS_STARTING__", name=f"agents_trigger_{rh}"))

        # ── 2. BUILD REQUIREMENTS ─────────────────────────────────────────────
        req_cache_key = f"_req_cache_{rh}"
        if req_cache_key in ctx.state:
            try:
                requirements = Requirements.model_validate_json(ctx.state[req_cache_key])
                logger.info(
                    "orchestrator.requirements.cache_hit",
                    session_id=_session_id,
                    run_hash=rh,
                )
            except Exception as exc:
                logger.error(
                    "orchestrator.requirements.cache_parse_failed",
                    session_id=_session_id,
                    run_hash=rh,
                    error=str(exc),
                    exc_info=True,
                )
                raise
        else:
            qa_payload = json.dumps({"original_request": effective_input, "answers": answers})
            logger.info(
                "orchestrator.requirements.building",
                session_id=_session_id,
                run_hash=rh,
                qa_count=len(answers),
                payload_chars=len(qa_payload),
            )
            t_req = time.perf_counter()
            try:
                requirements = await _run_structured(ctx, requirements_builder_agent, qa_payload, Requirements)
            except Exception as exc:
                elapsed_req = round((time.perf_counter() - t_req) * 1000, 1)
                logger.error(
                    "orchestrator.requirements.build_failed",
                    session_id=_session_id,
                    run_hash=rh,
                    elapsed_ms=elapsed_req,
                    error=str(exc),
                    exc_info=True,
                )
                raise
            elapsed_req = round((time.perf_counter() - t_req) * 1000, 1)
            ctx.state[req_cache_key] = requirements.model_dump_json(indent=2)
            logger.info(
                "orchestrator.requirements.built",
                session_id=_session_id,
                run_hash=rh,
                elapsed_ms=elapsed_req,
            )

        requirements_json = requirements.model_dump_json(indent=2)
        ctx.state["requirements_json"] = requirements_json

        # ── PROJECT CONTEXT (evolving assumptions, shared forward across stages) ─
        # Session-scoped (not run_hash-scoped) so it persists across feedback rounds.
        pc_key = "_project_context"
        if pc_key in ctx.state:
            project_context = ProjectContext.model_validate_json(ctx.state[pc_key])
        else:
            project_context = ProjectContext()
            ctx.state[pc_key] = project_context.model_dump_json()

        plan_summary = [s.parallel for s in requirements.execution_plan]
        # Human-readable plan: "stage 1: [hld] → stage 2: [lld, design_patterns]"
        plan_readable = " → ".join(
            f"stage {i+1}: {agents}" for i, agents in enumerate(plan_summary)
        )
        logger.info(
            "orchestrator.execution_plan",
            session_id=_session_id,
            stage_count=len(plan_summary),
            plan=plan_readable,
        )

        if not requirements.execution_plan:
            logger.error(
                "orchestrator.empty_execution_plan",
                session_id=_session_id,
                run_hash=rh,
            )
            raise ValueError("requirements_builder returned an empty execution_plan — cannot dispatch.")

        # ── 3. DISPATCH ───────────────────────────────────────────────────────

        delivery = await _delivery(_session_id)

        def _base_agent_input(name: str) -> dict:
            base = json.loads(requirements_json)
            if project_context.assumptions:
                base["project_context"] = project_context.model_dump()
            if name == "project_management":
                base["delivery"] = delivery
            base.update(_user_words(ctx.state))
            return base

        def _agent_input(name: str) -> str:
            existing_state_key = AGENT_OUTPUT_MAP[name][1]
            base = _base_agent_input(name)
            if not is_feedback:
                return json.dumps(base, indent=2)
            existing = ctx.state.get(existing_state_key, "")
            if not existing:
                return json.dumps(base, indent=2)
            base["feedback_context"] = effective_input
            base["feedback_instruction"] = CHANGE_ROUND_INSTRUCTION
            return _with_existing_document(json.dumps(base, indent=2), existing)

        def _agent_input_with_feedback(name: str, reason: str) -> str:
            """Build input for a targeted rerun of `name` after the stage judge
            found a conflict in its output, described by `reason`."""
            _, session_key = AGENT_OUTPUT_MAP[name]
            base = _base_agent_input(name)
            base["feedback_context"] = reason
            base["feedback_instruction"] = (
                "The review judge found an issue in your previous output (see feedback_context). "
                "existing_document is given after the JSON, between the markers. "
                "First, determine the nature of the issue:\n"
                "  - If the document is INCOMPLETE or TRUNCATED (missing sections, cuts off "
                "mid-sentence, or stops before covering all required content): discard "
                "existing_document and regenerate the FULL document from scratch.\n"
                "  - Otherwise: use existing_document as your starting point, revise ONLY the "
                "parts that conflict with the judge's finding, and keep all other content, "
                "structure, and decisions unchanged.\n"
                "In both cases, output the complete revised document."
            )
            return _with_existing_document(json.dumps(base, indent=2), collected.get(session_key, ""))

        async def _dispatch_agent(agent, name: str, agent_input) -> None:
            """Run one agent, write output to ctx.state, then save it as a new document version immediately."""
            logger.info(
                "orchestrator.agent.start",
                agent=name,
                model=getattr(agent, "model", None),
                session_id=_session_id,
            )
            t_agent = time.perf_counter()
            # An output with escaped text is not saved: the agent runs once more, and that output is saved.
            for attempt in (1, 2):
                try:
                    output = await ctx.run_node(agent, agent_input, use_sub_branch=True)
                except Exception as exc:
                    elapsed_agent = round((time.perf_counter() - t_agent) * 1000, 1)
                    logger.error(
                        "orchestrator.agent.run_failed",
                        agent=name,
                        session_id=_session_id,
                        elapsed_ms=elapsed_agent,
                        error=str(exc),
                        exc_info=True,
                    )
                    raise
                problems = syntax_problems(str(output))
                if not problems:
                    break
                logger.warning(
                    "orchestrator.agent.syntax_check_failed",
                    agent=name,
                    session_id=_session_id,
                    problems=problems,
                    attempt=attempt,
                )

            elapsed_agent = round((time.perf_counter() - t_agent) * 1000, 1)
            out_str = str(output)
            _, session_key = AGENT_OUTPUT_MAP[name]
            collected[session_key] = out_str
            ctx.state[session_key] = out_str
            ctx.state[f"_agent_cache_{rh}_{name}"] = out_str

            logger.info(
                "orchestrator.agent.done",
                agent=name,
                session_id=_session_id,
                elapsed_ms=elapsed_agent,
                output_chars=len(out_str),
            )

            key = await _save_document_version(owner_email, _session_id, name, session_key, out_str)
            ctx.state[f"{session_key}_storage_key"] = key

        for stage_idx, stage in enumerate(requirements.execution_plan):
            agent_names = [n for n in stage.parallel if n in AGENT_REGISTRY]
            if not agent_names:
                logger.warning(
                    "orchestrator.stage.no_valid_agents",
                    stage=stage_idx + 1,
                    requested=stage.parallel,
                    session_id=_session_id,
                )
                continue

            agents_in_stage = resolve_agents(agent_names)

            to_run_agents, to_run_names = [], []
            for agent, name in zip(agents_in_stage, agent_names):
                out_cache_key = f"_agent_cache_{rh}_{name}"
                if out_cache_key in ctx.state:
                    _, session_key = AGENT_OUTPUT_MAP[name]
                    cached_out = ctx.state[out_cache_key]
                    collected[session_key] = cached_out
                    ctx.state[session_key] = cached_out
                    logger.info(
                        "orchestrator.agent.cache_hit",
                        agent=name,
                        session_id=_session_id,
                        run_hash=rh,
                        cached_chars=len(cached_out),
                    )
                else:
                    to_run_agents.append(agent)
                    to_run_names.append(name)

            if to_run_agents:
                logger.info(
                    "orchestrator.stage.dispatching",
                    stage=stage_idx + 1,
                    agents=to_run_names,
                    session_id=_session_id,
                )

                # ── PER-AGENT JUDGE (first-come-first-serve) ─────────────────
                # Agents in this batch run fully in parallel. As each agent
                # finishes it queues for the judge via judge_lock — only ONE
                # judge runs at a time (sequential, first-come-first-serve).
                # This means the second agent's judge always sees the first
                # agent's new assumptions already in project_context.
                # The batch is complete only when all pipelines finish.
                pc_lock = asyncio.Lock()
                judge_lock = asyncio.Lock()

                async def _run_agent_pipeline(agent, name: str) -> None:
                    agent_judge_key = f"_stage_judge_{rh}_{stage_idx}_{name}"
                    if agent_judge_key in ctx.state:
                        return  # already done (HITL resume)

                    # ── initial agent run (fully parallel across batch) ──────
                    await _dispatch_agent(
                        agent,
                        name,
                        _agent_input(name),
                    )

                    # ── judge + optional rerun loop (sequential via lock) ────
                    # Acquire judge_lock so only one agent is judged at a time.
                    # Whichever agent finishes first acquires the lock first;
                    # its new assumptions are merged before the next agent's
                    # judge runs, giving true first-come-first-serve context.
                    async with judge_lock:
                        for attempt in range(MAX_JUDGE_RETRIES + 1):
                            _, session_key = AGENT_OUTPUT_MAP[name]
                            payload = {
                                "requirements": requirements.model_dump(),
                                "project_context": project_context.model_dump(),
                                "stage_outputs": {name: collected[session_key]},
                                **_user_words(ctx.state),
                            }
                            upstream = {
                                a: ctx.state[AGENT_OUTPUT_MAP[a][1]]
                                for a in upstream_agents(name)
                                if ctx.state.get(AGENT_OUTPUT_MAP[a][1])
                            }
                            if upstream:
                                payload["upstream_documents"] = upstream
                            judge_payload = json.dumps(payload)
                            logger.info(
                                "orchestrator.stage_judge.start",
                                session_id=_session_id,
                                stage=stage_idx + 1,
                                agent=name,
                                attempt=attempt,
                            )
                            t_judge = time.perf_counter()
                            try:
                                verdict = await _run_structured(ctx, judge_agent, judge_payload, JudgeVerdict)
                            except Exception as exc:
                                elapsed_judge = round((time.perf_counter() - t_judge) * 1000, 1)
                                logger.error(
                                    "orchestrator.stage_judge.run_failed",
                                    session_id=_session_id,
                                    stage=stage_idx + 1,
                                    agent=name,
                                    attempt=attempt,
                                    elapsed_ms=elapsed_judge,
                                    error=str(exc),
                                    exc_info=True,
                                )
                                raise
                            elapsed_judge = round((time.perf_counter() - t_judge) * 1000, 1)

                            if verdict.new_assumptions:
                                existing_keys = {a.key for a in project_context.assumptions}
                                added_assumptions = []
                                for a in verdict.new_assumptions:
                                    if a.key not in existing_keys:
                                        project_context.assumptions.append(a)
                                        existing_keys.add(a.key)
                                        added_assumptions.append(a)
                                ctx.state[pc_key] = project_context.model_dump_json()
                                if added_assumptions:
                                    logger.info(
                                        "orchestrator.stage_judge.new_assumptions",
                                        session_id=_session_id,
                                        stage=stage_idx + 1,
                                        agent=name,
                                        assumptions=[a.model_dump() for a in added_assumptions],
                                    )

                            agent_failed = bool(failed_agents(verdict, [name]))
                            reason = next(
                                (r.reason for r in verdict.results if r.agent == name), ""
                            )
                            logger.info(
                                "orchestrator.stage_judge.verdict",
                                session_id=_session_id,
                                stage=stage_idx + 1,
                                agent=name,
                                attempt=attempt,
                                verdict=verdict.verdict,
                                failed=agent_failed,
                                reason=reason if agent_failed else None,
                                new_assumptions=len(verdict.new_assumptions),
                                elapsed_ms=elapsed_judge,
                            )

                            if not agent_failed or attempt == MAX_JUDGE_RETRIES:
                                if agent_failed:
                                    logger.warning(
                                        "orchestrator.stage_judge.retries_exhausted",
                                        session_id=_session_id,
                                        stage=stage_idx + 1,
                                        agent=name,
                                        attempts=attempt + 1,
                                        reason=reason,
                                    )
                                break

                            logger.info(
                                "orchestrator.stage_judge.rerun",
                                session_id=_session_id,
                                stage=stage_idx + 1,
                                agent=name,
                                attempt=attempt,
                                reason=reason,
                            )
                            await _dispatch_agent(
                                AGENT_REGISTRY[name],
                                name,
                                _agent_input_with_feedback(name, reason)
                            )
                        ctx.state[agent_judge_key] = "1"

                t_stage = time.perf_counter()
                try:
                    await asyncio.gather(*[
                        _run_agent_pipeline(agent, name)
                        for agent, name in zip(to_run_agents, to_run_names)
                    ])
                    elapsed_stage = round((time.perf_counter() - t_stage) * 1000, 1)
                    logger.info(
                        "orchestrator.stage.complete",
                        stage=stage_idx + 1,
                        agents=to_run_names,
                        elapsed_ms=elapsed_stage,
                        session_id=_session_id,
                    )
                except Exception as exc:
                    logger.error(
                        "orchestrator.stage.dispatch_failed",
                        stage=stage_idx + 1,
                        agents=to_run_names,
                        session_id=_session_id,
                        error=str(exc),
                        exc_info=True,
                    )
                    raise

        logger.info(
            "orchestrator.workflow_done",
            session_id=_session_id,
            output_keys=list(collected.keys()),
            total_assumptions=len(project_context.assumptions),
        )
        output_msg_key = f"_output_msg_{rh}"
        if output_msg_key not in ctx.state:
            await _write_output_entry(_session_id)
            ctx.state[output_msg_key] = "1"
        ctx.state["_verdict"] = "pass"
        return collected

    except Exception as exc:
        logger.error(
            "orchestrator.workflow.unhandled_exception",
            session_id=_session_id,
            error_type=type(exc).__name__,
            error=str(exc),
            exc_info=True,
        )
        raise


root_agent = Workflow(
    name="root_agent",
    edges=[("START", orchestrator_workflow)],
)
