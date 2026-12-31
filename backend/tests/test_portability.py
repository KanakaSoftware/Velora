"""Tests for model choice, startup checks, model capabilities, schema retry and storage."""

import litellm  # (imported now: its import reloads .env, which would undo delenv below)
import pytest
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm
from pydantic import ValidationError

from app.agents.task_extractor.agent import task_extractor_agent
from app.core import llm
from app.core.config import settings
from app.core.parsing import run_agent_with_schema_retry
from app.judge.judge import judge_agent
from app.orchestrator import orchestrator as orch
from app.orchestrator.planner import AGENT_REGISTRY
from app.orchestrator.schemas import ReplyIntent
from app.services import uploads
from app.services.storage import ObjectStorage
from tests.support import DONE, fake_models, question, requires_db, text_pdf
from tests.test_persistence import docx_with_image
from tests.test_projects_runs_chat import OWNER, kinds, load_run, make_run, send

OPENROUTER_MODEL = "openrouter/anthropic/claude-sonnet-4.5"


def text_only_model(monkeypatch) -> None:
    """A model that isn't known to read PDFs or pictures."""
    for module in (orch, uploads):
        monkeypatch.setattr(module, "supports_pdf", lambda: False)
    monkeypatch.setattr(orch, "supports_images", lambda: False)


def request_text(request) -> str:
    return "\n".join(p.text for c in request.contents for p in (c.parts or []) if p.text)


# ── 1. build_model ────────────────────────────────────────────────────────────

def test_default_model_applies_to_every_agent():
    agents = [
        *AGENT_REGISTRY.values(), orch.answer_intent_agent, orch.pick_my_brain_agent,
        orch.requirements_builder_agent, orch.doc_reader_agent, judge_agent, task_extractor_agent,
    ]
    assert all(isinstance(a.model, Gemini) and a.model.model == settings.DEFAULT_MODEL for a in agents)


def test_build_model_by_name(monkeypatch):
    monkeypatch.setattr(settings, "DEFAULT_MODEL", "gemini-3.8-flash")
    model = llm.build_model()
    assert isinstance(model, Gemini) and model.model == "gemini-3.8-flash"
    opts = model.retry_options
    assert (opts.attempts, opts.initial_delay, opts.exp_base, opts.max_delay) == (7, 1, 2, 30)

    for name in ("openai/gpt-4.1", "anthropic/claude-sonnet-4-5", "openrouter/google/gemini-3.8-flash", OPENROUTER_MODEL):
        monkeypatch.setattr(settings, "DEFAULT_MODEL", name)
        model = llm.build_model()
        assert isinstance(model, LiteLlm) and model.model == name
        assert (model._additional_args["num_retries"], model._additional_args["timeout"]) == (6, 600)

    monkeypatch.setattr(settings, "DEFAULT_MODEL", "not-a-real-model")
    with pytest.raises(ValueError):
        llm.build_model()


def test_build_model_claude_on_google_cloud(monkeypatch):
    pytest.importorskip("anthropic")  # the optional vertex-claude extra
    from google.adk.models.anthropic_llm import Claude

    monkeypatch.setattr(settings, "DEFAULT_MODEL", "claude-sonnet-4@20250514")
    assert isinstance(llm.build_model(), Claude)


# ── 2. startup model check ────────────────────────────────────────────────────

def test_startup_check_reports_missing_provider_key(monkeypatch):
    monkeypatch.setattr(settings, "DEFAULT_MODEL", OPENROUTER_MODEL)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match=f"^DEFAULT_MODEL is {OPENROUTER_MODEL} but OPENROUTER_API_KEY is not set$"):
        llm.check_model_environment()

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    llm.check_model_environment()


# ── 3. doc_reader by model capability ─────────────────────────────────────────

@requires_db
async def test_pdf_as_text_and_document_images_unread_when_model_cannot_read_them(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [question("Which database?")])
    text_only_model(monkeypatch)
    monkeypatch.setattr(uploads, "known_without_images", lambda: True)
    sid = (await make_run(api))["run_id"]
    files = [
        ("files", ("spec.pdf", text_pdf("Opening hours 9 to 5"), "application/pdf")),
        ("files", ("brd.docx", docx_with_image(), "application/octet-stream")),
    ]

    resp = await send(api, sid, message="Build it", files=files)

    assert resp.status_code == 200, resp.text
    assert models["doc_reader"].calls == 0  # nothing left for the model to read
    asked = request_text(models["pick_my_brain"].requests[0])
    assert "UPLOADED DOCUMENT CONTENT:\\nOpening hours 9 to 5" in asked and "Requirements with a diagram" in asked
    assert (await load_run(sid)).messages[0]["unread_images"] == ["brd.docx"]


@requires_db
async def test_uploaded_picture_is_sent_to_a_model_litellm_does_not_list(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [question("Which database?")])
    text_only_model(monkeypatch)
    sid = (await make_run(api))["run_id"]

    await send(api, sid, message="Build it", files=[("files", ("photo.png", b"png", "image/png"))])

    blobs = [p.inline_data for c in models["doc_reader"].requests[0].contents for p in c.parts if p.inline_data]
    assert [(b.mime_type, b.data) for b in blobs] == [("image/png", b"png")]


@pytest.mark.parametrize(("model", "listed", "known"), [
    ("openai/model", {"model": {"supports_vision": False}}, True),
    ("groq/model", {"groq/model": {"supports_vision": False}}, True),
    ("openai/model", {"model": {"supports_vision": True}}, False),
    ("openai/model", {"model": {}}, False),  # listed, but left blank
    ("openai/google/gemma-4-e4b", {}, False),  # not listed, e.g. a local model
    ("gemini-2.5-flash", {}, False),
])
def test_only_a_clear_no_means_the_model_reads_no_images(monkeypatch, model, listed, known):
    monkeypatch.setattr(settings, "DEFAULT_MODEL", model)
    monkeypatch.setattr(litellm, "model_cost", listed)
    assert llm.known_without_images() is known


@requires_db
async def test_pdf_sent_to_doc_reader_when_model_reads_pdfs(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [question("Which database?")])
    monkeypatch.setattr(orch, "supports_pdf", lambda: True)
    sid = (await make_run(api))["run_id"]
    pdf = text_pdf("Opening hours 9 to 5")

    resp = await send(api, sid, message="Build it", files=[("files", ("spec.pdf", pdf, "application/pdf"))])

    assert resp.status_code == 200, resp.text
    assert models["doc_reader"].calls == 1
    blobs = [p.inline_data for c in models["doc_reader"].requests[0].contents for p in c.parts if p.inline_data]
    assert [(b.mime_type, b.data) for b in blobs] == [("application/pdf", pdf)]


# ── 4. schema retry ───────────────────────────────────────────────────────────

async def test_schema_retry_once_then_raise():
    valid = '{"needs_permission": true, "stop_interview": false}'
    inputs: list[str] = []

    def runner(replies: list[str]):
        async def run(text: str) -> str:
            inputs.append(text)
            return replies[len(inputs) - 1]
        return run

    signal = await run_agent_with_schema_retry(runner(["not json", valid]), "payload", ReplyIntent)
    assert signal.needs_permission is True
    assert inputs[0] == "payload"
    assert inputs[1].startswith("payload\n\nYour previous output was invalid JSON for this schema: ")

    inputs.clear()
    with pytest.raises(ValidationError):
        await run_agent_with_schema_retry(runner(["not json", "still not json"]), "payload", ReplyIntent)
    assert len(inputs) == 2


@requires_db
async def test_orchestrator_replay_does_not_retry_again(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, ["not json", question("Which database?"), DONE])
    sid = (await make_run(api))["run_id"]

    resp = await send(api, sid, message="Build it")
    assert resp.json()["question"]["content"] == "Which database?"
    assert models["pick_my_brain"].calls == 2  # invalid output, then the retry

    resp = await send(api, sid, answer="PostgreSQL")
    assert resp.json()["status"] == "generating_spec"
    assert models["pick_my_brain"].calls == 3  # the resume replays both earlier calls without the model
    assert kinds(await load_run(sid))[:3] == ["request", "question", "answer"]


# ── 5. ObjectStorage ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("backend", ["file", "memory"])
async def test_object_storage_write_then_read(backend, tmp_path):
    url = (tmp_path / "files").as_uri() if backend == "file" else "memory:///"
    store = ObjectStorage(url)
    key = f"{OWNER}/project/run/documents/v1/hld.md"

    assert await store.write(key, b"# HLD", "text/markdown") == key
    assert await store.read(key) == b"# HLD"
    if backend == "file":
        assert (tmp_path / "files" / OWNER / "project" / "run" / "documents" / "v1" / "hld.md").is_file()
