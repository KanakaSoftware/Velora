"""Test helpers: skip markers, fake storage, fake models and fake runner events."""
import json
import os
from typing import AsyncGenerator

import pytest
from google.adk.events import Event
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types as genai_types

from app.core.constants import REQUEST_INPUT_FUNCTION_CALL_NAME
from app.judge.judge import judge_agent
from app.orchestrator import orchestrator as orch
from app.orchestrator.planner import AGENT_REGISTRY

requires_db = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set")
requires_gemini = pytest.mark.skipif(not os.getenv("GOOGLE_API_KEY"), reason="needs Gemini")

DONE = json.dumps({"message": "", "question": "", "recommendation": "", "done": True})
FAR_END_DATE = "2099-12-31"  # target_end_date for first requests in tests
JUDGE_PASS = json.dumps({"verdict": "pass", "results": [], "new_assumptions": []})


class FakeStorage:
    """In-memory DocumentStorage."""

    def __init__(self):
        self.files: dict[str, tuple[bytes, str]] = {}

    async def write(self, key: str, data: bytes, content_type: str) -> str:
        self.files[key] = (data, content_type)
        return key

    async def read(self, key: str) -> bytes:
        return self.files[key][0]


class FakeLlm(BaseLlm):
    """Replies with `replies` in order (the last one repeats), counts real calls and keeps
    each request. On replay ADK serves recorded replies without calling the model."""
    replies: list[str]
    calls: int = 0
    requests: list[LlmRequest] = []

    async def generate_content_async(self, llm_request, stream=False) -> AsyncGenerator[LlmResponse, None]:
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        self.requests.append(llm_request)
        yield LlmResponse(content=genai_types.Content(role="model", parts=[genai_types.Part(text=reply)]))


class IntentLlm(FakeLlm):
    """answer_intent stand-in. A final check takes its reply from `final_replies` (Yes once they
    are used up); every other call takes the next of `replies`, so a check never shifts them."""
    final_replies: list[str] = []
    replied: int = 0
    final_replied: int = 0

    def reply_to(self, payload: dict) -> str:
        """The scripted reply for this classifier input."""
        if payload["is_final_check"]:
            self.final_replied += 1
            if self.final_replied <= len(self.final_replies):
                return self.final_replies[self.final_replied - 1]
            return intent(accepts_recommendation=True)
        self.replied += 1
        return self.replies[min(self.replied, len(self.replies)) - 1]

    async def generate_content_async(self, llm_request, stream=False) -> AsyncGenerator[LlmResponse, None]:
        reply = self.reply_to(json.loads("".join(p.text or "" for p in llm_request.contents[-1].parts or [])))
        self.calls += 1
        self.requests.append(llm_request)
        yield LlmResponse(content=genai_types.Content(role="model", parts=[genai_types.Part(text=reply)]))


class EchoIntentLlm(IntentLlm):
    """answer_intent stand-in: a reply is a plain answer, feedback asks to edit the documents,
    and a final check gets Yes."""

    def reply_to(self, payload: dict) -> str:
        """Yes on a final check, the reply as answer_part on a question, doc_edit on feedback."""
        if payload["is_final_check"]:
            return intent(accepts_recommendation=True)
        return intent(payload["answer"]) if payload["question"] else intent(doc_edit=True)


def question(
    text: str,
    recommendation: str = "Your call",
    message: str = "",
    final: bool = False,
    topic: str = "",
    kind: str = "question",
    done: bool = False,
) -> str:
    return json.dumps({
        "message": message, "question": text, "recommendation": recommendation,
        "done": done, "is_final_check": final, "topic": topic, "turn_kind": kind,
    })


def intent(answer: str | None = None, **fields) -> str:
    """An answer_intent reply: answer is answer_part; other ReplyIntent fields as keywords."""
    return json.dumps({"answer_part": answer, **fields})


def fake_models(
    monkeypatch,
    pick_my_brain: list[str],
    intents: list[str] | None = None,
    plan: list[str] | None = None,
    doc_text: str = "Extracted document text",
    final_replies: list[str] | None = None,
) -> dict[str, FakeLlm]:
    """Point every agent the orchestrator uses at a FakeLlm; no real model is called.
    Final checks are answered from `final_replies`, then with Yes."""
    plan = plan or ["hld"]
    intent_model = (
        IntentLlm(model="fake", replies=intents, final_replies=final_replies or [])
        if intents else EchoIntentLlm(model="fake", replies=[""])
    )
    models = {
        "pick_my_brain": FakeLlm(model="fake", replies=pick_my_brain),
        "answer_intent": intent_model,
        "requirements_builder": FakeLlm(
            model="fake", replies=[json.dumps({"goal": "g", "execution_plan": [{"parallel": plan}]})]
        ),
        "doc_reader": FakeLlm(model="fake", replies=[doc_text]),
        "judge": FakeLlm(model="fake", replies=[JUDGE_PASS]),
    }
    monkeypatch.setattr(orch.pick_my_brain_agent, "model", models["pick_my_brain"])
    monkeypatch.setattr(orch.answer_intent_agent, "model", models["answer_intent"])
    monkeypatch.setattr(orch.requirements_builder_agent, "model", models["requirements_builder"])
    monkeypatch.setattr(orch.doc_reader_agent, "model", models["doc_reader"])
    monkeypatch.setattr(judge_agent, "model", models["judge"])
    for name in plan:
        models[name] = FakeLlm(model="fake", replies=[f"# {name} document"])
        monkeypatch.setattr(AGENT_REGISTRY[name], "model", models[name])
    return models


def first_request_dates(data: dict) -> dict:
    """data with a default target_end_date when it is a first request (message or repo_url)."""
    if "message" in data or "repo_url" in data:
        return {"target_end_date": FAR_END_DATE, **data}
    return data


def auth(email: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {email}"}


async def create_project(api, email: str, name: str = "Clinic booking") -> str:
    resp = await api.post("/v1/projects", json={"name": name}, headers=auth(email))
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def create_run(api, email: str, project_id: str) -> dict:
    resp = await api.post(f"/v1/projects/{project_id}/runs", headers=auth(email))
    assert resp.status_code == 201, resp.text
    return resp.json()


def text_pdf(text: str) -> bytes:
    """A one-page PDF whose text layer is `text`."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)


def question_event(question: str = "Which database?", interrupt_id: str = "interrupt-1") -> Event:
    """An event like the one ADK emits when the workflow asks the user a question."""
    return Event(
        author="root_agent",
        invocation_id="test-invocation",
        content=genai_types.Content(
            role="model",
            parts=[genai_types.Part(function_call=genai_types.FunctionCall(
                name=REQUEST_INPUT_FUNCTION_CALL_NAME,
                id=interrupt_id,
                args={"message": question},
            ))],
        ),
    )
