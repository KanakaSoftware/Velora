"""Tests for sections, extraction, chunking, scheduling, draft edits, save, board status and recovery."""
import asyncio
import json
from datetime import date

from sqlalchemy import func, select

from app.agents.task_extractor.agent import task_extractor_agent
from app.core.constants import TASK_EXTRACT_CHUNK_CHARS
from app.db.models import RunStatus, Task
from app.db.session import session_scope
from app.orchestrator.orchestrator import _save_document_version
from app.repositories import projects, runs
from app.schemas.messages import ERROR_TEXTS, TASKS_INTERRUPTED_TEXT
from app.services import task_generation
from app.services import workflow_service as ws
from app.services.scheduler import schedule
from app.services.sections import split_sections
from app.services.task_generation import NO_PLAN_MESSAGE, split_pm
from tests.support import (
    DONE,
    FakeLlm,
    auth,
    create_project,
    create_run,
    fake_models,
    question,
    question_event,
    requires_db,
)
from tests.test_projects_runs_chat import fake_runner, load_run, wait_agents
from tests.test_projects_runs_chat import send as chat_send

pytestmark = requires_db

OWNER = "tasks-owner@example.com"

SPEC_MD = """# Specification
## Functional requirements
### FR-001 — Patient books an appointment
Patients pick a free slot.
### FR-002 — Patient cancels
Cancel up to 24h before.
"""
LLD_MD = """# LLD
## Appointments API
POST /appointments returns 201.
"""
PM_MD = """# Project plan
### Artifact 1 — Work Breakdown Structure

EPIC: EP-01 | Booking
  USER STORY: US-01 | Patient books an appointment
    Dependencies: NONE
    TASK: T-01 | Create appointments table
      Type: Database
      Estimate: 0.5
      Dependencies: T-99
    TASK: T-02 | Create POST /appointments
      Type: API
      Dependencies: T-01
      SUB-TASK: ST-01 | Validate the slot
        Estimate: 1
      SUB-TASK: ST-02 | Persist the booking
        Estimate: 0.5
  USER STORY: US-02 | Patient cancels
    Dependencies: US-01
    TASK: T-03 | Create DELETE /appointments
      Type: API
      Estimate: 1
      Dependencies: T-02

### Artifact 2 — Implementation Plan
IMPLEMENTATION PLAN
"""


def item(key: str, item_type: str, parent: str | None, **fields) -> dict:
    return {"item_key": key, "item_type": item_type, "parent_key": parent, "title": f"{key} title", **fields}


# What the fake extractor returns for PM_MD: ST-02 is left out, US-01 has an unknown spec_ref
# and T-02 a dependency of another type. Estimates are story points.
ITEMS = [
    item("EP-01", "epic", None),
    item("US-01", "story", "EP-01", spec_refs=["specification#FR-001", "specification#FR-999"]),
    item("T-01", "task", "US-01", type="Database", estimate=0.5, spec_refs=["lld#appointments-api"]),
    item("T-02", "task", "US-01", type="API", depends_on_keys=["T-01", "US-01"]),
    item("ST-01", "subtask", "T-02", estimate=1),
    item("US-02", "story", "EP-01", depends_on_keys=["US-01"], spec_refs=["specification#FR-002"]),
    item("T-03", "task", "US-02", type="API", estimate=1, depends_on_keys=["T-02"]),
]


# ── helpers ───────────────────────────────────────────────────────────────────

def fake_extractor(monkeypatch, *item_lists: list[dict]) -> FakeLlm:
    model = FakeLlm(model="fake", replies=[json.dumps({"items": items}) for items in item_lists or [ITEMS]])
    monkeypatch.setattr(task_extractor_agent, "model", model)
    return model


async def ready_run(api, pm: str | None = PM_MD, email: str = OWNER) -> str:
    """A spec_ready run (Mon 2026-10-12 to Fri 2026-10-30) with specification, lld and pm documents."""
    project_id = await create_project(api, email)
    sid = (await create_run(api, email, project_id))["run_id"]
    await _save_document_version(email, sid, "specification", "specification_output", SPEC_MD)
    await _save_document_version(email, sid, "lld", "lld_output", LLD_MD)
    if pm is not None:
        await _save_document_version(email, sid, "project_management", "pm_plan", pm)
    await set_run(sid, status=RunStatus.SPEC_READY, start_date=date(2026, 10, 12), target_end_date=date(2026, 10, 30))
    return sid


async def send(api, run_id: str, **data):
    return await chat_send(api, run_id, OWNER, **data)


async def set_run(sid: str, **fields) -> None:
    async with session_scope() as db:
        run = await runs.get(db, sid)
        for name, value in fields.items():
            setattr(run, name, value)


async def generate(api, sid: str, email: str = OWNER, **body):
    """POST generate and wait for the background job."""
    resp = await api.post(f"/v1/runs/{sid}/tasks/generate", json=body or None, headers=auth(email))
    if resp.status_code == 202:
        await ws._agent_tasks[sid]
    return resp


async def task_list(api, sid: str, which: str | None = None) -> dict:
    resp = await api.get(f"/v1/runs/{sid}/tasks", params={"list": which} if which else None, headers=auth(OWNER))
    assert resp.status_code == 200, resp.text
    return resp.json()


def by_key(body: dict) -> dict[str, dict]:
    return {t["item_key"]: t for t in body["tasks"]}


async def finalize(api, sid: str):
    return await api.post(f"/v1/runs/{sid}/tasks/finalize", headers=auth(OWNER))


async def patch(api, task_id: str, **body):
    return await api.patch(f"/v1/tasks/{task_id}", json=body, headers=auth(OWNER))


async def set_status(api, task_id: str, value: str):
    return await api.patch(f"/v1/tasks/{task_id}/status", json={"status": value}, headers=auth(OWNER))


async def card_count(sid: str, list_no: int | None = None) -> int:
    async with session_scope() as db:
        query = select(func.count()).where(Task.run_id == sid)
        if list_no is not None:
            query = query.where(Task.list_no == list_no)
        return await db.scalar(query)


# ── 1. split_sections ─────────────────────────────────────────────────────────

def test_split_sections():
    md = """# Spec
## Payments API
text
```
# not a heading
```
**EPIC: EP-01 | bold, not a heading**
### FR-001 — Book
body one
### FR-001 again
## Payments API
#### Deep
"""
    sections = split_sections("lld", 2, md)
    assert [s.id for s in sections] == [
        "lld#spec", "lld#payments-api", "lld#FR-001", "lld#FR-001-2", "lld#payments-api-2", "lld#deep",
    ]
    assert [s.level for s in sections] == [1, 2, 3, 3, 2, 4]
    assert sections[2].heading == "FR-001 — Book" and sections[2].version == 2

    # A body ends at the next heading of the same or a higher level: editing FR-001's text
    # changes FR-001 and its parent, not its sibling.
    changed = split_sections("lld", 3, md.replace("body one", "body two"))
    same = [a.content_hash == b.content_hash for a, b in zip(sections, changed)]
    assert same == [False, False, False, True, True, True]


# ── 2. extraction ─────────────────────────────────────────────────────────────

async def test_extraction_inserts_hierarchy_and_reports_missing(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)

    resp = await generate(api, sid)
    assert resp.status_code == 202 and resp.json() == {"run_id": sid, "status": "generating_tasks", "list_no": 1}

    run = await load_run(sid)
    assert run.status == RunStatus.TASKS_DRAFT and run.draft_list_no == 1 and run.previous_status is None
    assert run.task_source_versions == {"specification": 1, "lld": 1, "project_management": 1}
    output = run.messages[-1]
    assert (output["kind"], output["content"], output["task_count"]) == ("output", "7 task cards are ready", 7)
    assert output["missing_items"] == ["ST-02"]  # T-99 appears only in a Dependencies line

    cards = by_key(await task_list(api, sid))
    assert list(cards) == ["EP-01", "US-01", "T-01", "T-02", "ST-01", "US-02", "T-03"]
    assert cards["US-01"]["parent_id"] == cards["EP-01"]["id"]
    assert cards["ST-01"]["parent_id"] == cards["T-02"]["id"]
    assert cards["T-02"]["depends_on"] == [cards["T-01"]["id"]]
    assert cards["US-02"]["depends_on"] == [cards["US-01"]["id"]]
    assert cards["US-01"]["spec_refs"] == ["specification#FR-001"]
    assert (cards["T-01"]["type"], cards["T-01"]["estimate_unit"]) == ("database", "points")
    assert (cards["US-01"]["estimate"], cards["US-01"]["estimate_unit"]) == (None, None)
    assert cards["EP-01"]["status"] is None and cards["T-01"]["status"] == "backlog"


# ── 3. chunking ───────────────────────────────────────────────────────────────

async def test_long_pm_is_split_per_epic(api, monkeypatch):
    padding = "x" * (TASK_EXTRACT_CHUNK_CHARS // 2)
    epics = "".join(
        f"**EPIC: EP-0{n}** | Epic {n}\n  {padding}\n  USER STORY: US-0{n} | Story {n}\n" for n in (1, 2, 3)
    )
    pm = f"# Plan header\n{epics}\n### Artifact 2 — Implementation Plan\nEPIC: EP-09 | not in the WBS\n"

    chunks = split_pm(pm)
    assert len(chunks) == 3
    assert all(c.startswith("# Plan header\n") for c in chunks)
    assert "US-03" in chunks[2] and "Artifact 2" not in chunks[2] and "EP-09" not in chunks[2]

    fake_extractor(monkeypatch, *[
        [item(f"EP-0{n}", "epic", None), item(f"US-0{n}", "story", f"EP-0{n}")] for n in (1, 2, 3)
    ])
    sid = await ready_run(api, pm=pm)
    await generate(api, sid)
    assert list(by_key(await task_list(api, sid))) == ["EP-01", "US-01", "EP-02", "US-02", "EP-03", "US-03"]


# ── 4. scheduler ──────────────────────────────────────────────────────────────

def test_scheduler_dates():
    def card(key, item_type, parent=None, position=0, estimate=None, depends=()):
        return Task(id=key, item_type=item_type, parent_id=parent, position=position,
                    estimate=estimate, depends_on=list(depends))

    cards = [
        card("E", "epic"),
        card("S1", "story", "E", 0),
        card("A", "task", "S1", 0, 1),
        card("B", "task", "S1", 1, 1.5, depends=["A"]),  # 2 days, after A
        card("C", "task", "S1", 2, 0.5),                 # parallel with A
        card("D", "task", "S1", 3),                      # has sub-tasks: not scheduled itself
        card("D1", "subtask", "D", 0, 1),
        card("D2", "subtask", "D", 1, 2),
        card("S2", "story", "E", 1, depends=["S1"]),
        card("F", "task", "S2", 0, 0.1),
    ]
    friday = date(2026, 10, 16)
    overflow = schedule(cards, friday, date(2026, 10, 19), 8)
    dates = {c.id: (c.planned_start, c.planned_end) for c in cards}

    assert dates["A"] == (friday, friday)
    assert dates["C"] == (friday, friday)                            # overlaps A
    assert dates["B"] == (date(2026, 10, 19), date(2026, 10, 20))   # weekend skipped
    assert dates["D"] == (None, None)
    assert dates["D2"] == (friday, date(2026, 10, 19))
    assert dates["F"] == (date(2026, 10, 21), date(2026, 10, 21))   # after every leaf of S1
    assert dates["S1"] == dates["E"] == (None, None)
    assert overflow == (True, 2)
    assert schedule(cards, friday, date(2026, 10, 30), 8) == (False, 0)


# ── 5. PATCH a draft card ─────────────────────────────────────────────────────

async def test_patch_draft_card(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)
    cards = by_key(await task_list(api, sid))
    t1, t2, t3 = cards["T-01"], cards["T-02"], cards["T-03"]

    ok = await patch(api, t1["id"], title="Create the appointments table", spec_refs=["specification#FR-001"])
    assert ok.status_code == 200 and ok.json()["is_edited"] is True
    assert (await patch(api, t1["id"], spec_refs=["hld#nope"])).status_code == 422
    assert (await patch(api, t1["id"], depends_on=[cards["US-01"]["id"]])).status_code == 422  # other type
    assert (await patch(api, t1["id"], depends_on=[t1["id"]])).status_code == 422             # self
    assert (await patch(api, t1["id"], depends_on=[t3["id"]])).status_code == 422             # T-03→T-02→T-01
    assert (await patch(api, t1["id"], parent_id=cards["EP-01"]["id"])).status_code == 422    # wrong level
    assert (await patch(api, cards["EP-01"]["id"], parent_id=cards["US-01"]["id"])).status_code == 422
    assert (await patch(api, t1["id"], item_type="story")).status_code == 422
    assert (await patch(api, t1["id"], status="done")).status_code == 422
    assert (await patch(api, t1["id"], persona="Nurse")).status_code == 422                   # stories only

    # A longer T-01 pushes T-02's sub-task (and the story roll-up) later.
    assert cards["ST-01"]["planned_start"] == "2026-10-13"
    await patch(api, t1["id"], estimate=2)
    after = by_key(await task_list(api, sid))
    assert after["T-01"]["planned_end"] == "2026-10-13"
    assert after["ST-01"]["planned_start"] == "2026-10-14"
    assert after["US-01"]["planned_end"] == after["ST-01"]["planned_end"]

    # Moving T-02 to US-02 renumbers the siblings on both sides.
    moved = await patch(api, t2["id"], parent_id=cards["US-02"]["id"], position=0)
    assert moved.status_code == 200
    after = by_key(await task_list(api, sid))
    assert (after["T-02"]["position"], after["T-03"]["position"], after["T-01"]["position"]) == (0, 1, 0)

    await finalize(api, sid)
    final = await patch(api, t1["id"], title="Too late")
    assert final.status_code == 409
    assert final.json()["detail"] == "Saved task lists can't be edited. Regenerate to change them."


# ── 6. DELETE a draft card ────────────────────────────────────────────────────

async def test_delete_story_cascades_and_unlinks(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)
    cards = by_key(await task_list(api, sid))
    assert cards["T-03"]["planned_start"] == "2026-10-14"  # after T-02's sub-task

    resp = await api.delete(f"/v1/tasks/{cards['US-01']['id']}", headers=auth(OWNER))
    assert resp.status_code == 200
    assert [d["item_key"] for d in resp.json()["deleted"]] == ["US-01", "T-01", "T-02", "ST-01"]
    assert sorted(u["item_key"] for u in resp.json()["unlinked"]) == ["T-03", "US-02"]

    after = by_key(await task_list(api, sid))
    assert list(after) == ["EP-01", "US-02", "T-03"]
    assert after["US-02"]["depends_on"] == [] and after["T-03"]["depends_on"] == []
    assert after["T-03"]["planned_start"] == "2026-10-12"  # schedule recomputed


# ── 7. finalize ───────────────────────────────────────────────────────────────

async def test_finalize_stores_versioned_tasks_json(api, monkeypatch, fake_storage):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)

    resp = await finalize(api, sid)
    assert resp.status_code == 200 and resp.json()["list"] == "final"
    run = await load_run(sid)
    assert run.status == RunStatus.TASKS_FINALIZED and run.final_list_no == 1 and run.tasks_finalized_at
    assert run.draft_list_no is None and run.task_source_versions is None
    assert run.final_source_versions == {"specification": 1, "lld": 1, "project_management": 1}
    assert run.messages[-1]["content"] == "Task list saved (7 cards)"

    v1 = f"{OWNER}/{run.project_id}/{sid}/tasks/v1/tasks.json"
    data, content_type = fake_storage.files[v1]
    assert content_type == "application/json"
    saved = json.loads(data)
    assert saved["list"] == "final" and len(saved["tasks"]) == 7
    assert "stale" not in saved["tasks"][0] and "superseded" not in saved["tasks"][0] and "lists" not in saved
    assert (await finalize(api, sid)).status_code == 409

    await generate(api, sid)
    await finalize(api, sid)
    assert f"{OWNER}/{run.project_id}/{sid}/tasks/v2/tasks.json" in fake_storage.files
    assert v1 in fake_storage.files

    # The earlier list's cards stay on the board as superseded; final and summary cover the current list only.
    final = await task_list(api, sid, "final")
    assert {t["list_no"] for t in final["tasks"]} == {2} and final["summary"]["total"] == 6 and "lists" not in final
    board = await task_list(api, sid, "board")
    assert board["list"] == "board" and board["list_no"] == 2 and board["summary"]["total"] == 6
    assert [(t["list_no"], t["superseded"]) for t in board["tasks"]] == [(2, False)] * 7 + [(1, True)] * 7
    assert [(l["list_no"], l["superseded"]) for l in board["lists"]] == [(2, False), (1, True)]

    docs = (await api.get(f"/v1/runs/{sid}/documents", headers=auth(OWNER))).json()["documents"]
    assert "tasks" not in [d["doc"] for d in docs]
    export = await api.get(f"/v1/runs/{sid}/tasks/export", headers=auth(OWNER))
    assert export.status_code == 200 and json.loads(export.content)["list_no"] == 2
    assert export.headers["content-disposition"] == 'attachment; filename="run-1-tasks.json"'


# ── 8. board status ───────────────────────────────────────────────────────────

async def test_status_updates_on_saved_cards(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)
    await finalize(api, sid)
    body = await task_list(api, sid, "final")
    cards = by_key(body)
    assert {t["status"] for t in body["tasks"] if t["item_type"] != "epic"} == {"backlog"}

    for key in ("US-01", "T-01", "ST-01"):
        for value in ("to_do", "in_progress", "in_review", "done", "backlog"):
            resp = await set_status(api, cards[key]["id"], value)
            assert resp.status_code == 200 and resp.json()["status"] == value
    await set_status(api, cards["T-01"]["id"], "done")
    await set_status(api, cards["US-02"]["id"], "in_review")

    after = by_key(await task_list(api, sid, "final"))
    assert after["T-01"]["status"] == "done" and after["US-01"]["status"] == "backlog"  # no roll-up
    assert after["T-02"]["status"] == after["ST-01"]["status"] == "backlog"
    summary = (await task_list(api, sid, "final"))["summary"]
    assert summary["by_status"] == {"backlog": 4, "to_do": 0, "in_progress": 0, "in_review": 1, "done": 1}
    assert (summary["done"], summary["total"]) == (1, 6)

    epic = await set_status(api, cards["EP-01"]["id"], "done")
    assert epic.status_code == 422 and epic.json()["detail"] == "Epics are not on the board."
    assert (await set_status(api, cards["T-01"]["id"], "blocked")).status_code == 422

    await generate(api, sid)
    draft_card = by_key(await task_list(api, sid, "draft"))["T-01"]
    resp = await set_status(api, draft_card["id"], "done")
    assert resp.status_code == 409 and resp.json()["detail"] == "Status can be changed after the task list is saved."

    # After the new list is saved, the old cards are superseded and their status can still change.
    await finalize(api, sid)
    resp = await set_status(api, cards["T-02"]["id"], "in_progress")
    assert resp.status_code == 200 and resp.json()["superseded"] is True and resp.json()["stale"] is False


# ── 9. regenerate needs confirmation ──────────────────────────────────────────

async def test_regenerate_requires_confirm(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)
    await patch(api, by_key(await task_list(api, sid))["T-01"]["id"], title="Edited")

    resp = await generate(api, sid)
    assert resp.status_code == 409
    assert resp.json() == {
        "detail": "Regenerating will replace your edited draft.",
        "code": "confirm_required", "edited_draft_cards": 1,
    }
    assert (await generate(api, sid, confirm=True)).status_code == 202
    await finalize(api, sid)
    old = by_key(await task_list(api, sid, "final"))["T-02"]
    await set_status(api, old["id"], "in_progress")

    # Moved cards need no confirmation: saving the new list keeps them on the board as superseded.
    assert (await generate(api, sid)).status_code == 202
    await finalize(api, sid)
    assert (await load_run(sid)).final_list_no == 3
    kept = (await api.get(f"/v1/tasks/{old['id']}", headers=auth(OWNER))).json()
    assert (kept["status"], kept["superseded"]) == ("in_progress", True)
    assert by_key(await task_list(api, sid, "final"))["T-02"]["status"] == "backlog"
    board = await task_list(api, sid, "board")
    assert [l["list_no"] for l in board["lists"]] == [3, 2]  # the discarded draft 1 was replaced, never saved


# ── 10. feedback after finalize ───────────────────────────────────────────────

async def test_feedback_after_finalize_returns_to_tasks_finalized(api, monkeypatch, fake_storage):
    models = fake_models(
        monkeypatch, [question("Q0?"), DONE, DONE, question("Q1?"), DONE], plan=["specification", "project_management"]
    )
    models["specification"].replies = [SPEC_MD, SPEC_MD.replace("a free slot", "any slot")]
    fake_extractor(monkeypatch, [
        item("EP-01", "epic", None),
        item("US-01", "story", "EP-01", spec_refs=["specification#FR-001"]),
        item("US-02", "story", "EP-01", spec_refs=["specification#FR-002"]),
    ])
    project_id = await create_project(api, OWNER)
    sid = (await create_run(api, OWNER, project_id))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await send(api, sid, answer="A0")
    await wait_agents(sid)
    await generate(api, sid)
    await finalize(api, sid)

    # Feedback without a follow-up question.
    resp = await send(api, sid, feedback="Allow any slot")
    assert resp.status_code == 200 and resp.json()["status"] == "generating_spec"
    await wait_agents(sid)
    assert (await load_run(sid)).status == RunStatus.TASKS_FINALIZED

    run_out = (await api.get(f"/v1/runs/{sid}", headers=auth(OWNER))).json()
    assert run_out["specs_changed_since_tasks"] is True
    cards = by_key(await task_list(api, sid, "final"))
    assert (cards["US-01"]["stale"], cards["US-02"]["stale"]) == (True, False)

    # Feedback with a follow-up question: step 4 stays done and status updates still work.
    resp = await send(api, sid, feedback="One more change")
    assert resp.json()["status"] == "qna_waiting"
    steps = {s["key"]: s for s in (await api.get(f"/v1/runs/{sid}", headers=auth(OWNER))).json()["steps"]}
    assert (steps["tasks"]["state"], steps["tasks"]["progress"]) == ("done", "0 of 2 done")
    assert (await set_status(api, cards["US-01"]["id"], "done")).status_code == 200
    resp = await send(api, sid, answer="A1")
    assert resp.json()["status"] == "generating_spec"
    await wait_agents(sid)
    assert (await load_run(sid)).status == RunStatus.TASKS_FINALIZED


# ── 11. generation failure ────────────────────────────────────────────────────

async def test_generation_failure_restores_previous_status(api, monkeypatch):
    monkeypatch.setattr(task_extractor_agent, "model", FakeLlm(model="fake", replies=["not json"]))
    sid = await ready_run(api)
    await generate(api, sid)

    run = await load_run(sid)
    assert run.status == RunStatus.SPEC_READY and run.previous_status is None
    assert run.failed_step is None and run.error is None
    assert (run.messages[-1]["error_code"], run.messages[-1]["content"]) == (
        "model_output_error", ERROR_TEXTS["model_output_error"],
    )
    assert await card_count(sid) == 0

    no_plan = await ready_run(api, pm=None)
    await generate(api, no_plan)
    run = await load_run(no_plan)
    assert run.status == RunStatus.SPEC_READY and run.messages[-1]["content"] == NO_PLAN_MESSAGE


# ── 12. project status and needs attention ────────────────────────────────────

async def test_project_ready_and_task_draft_card(api):
    email = "tasks-overview@example.com"
    pid = await create_project(api, email)
    finished = (await create_run(api, email, pid))["run_id"]
    await create_run(api, email, pid)  # still `created`: ignored
    await set_run(finished, status=RunStatus.TASKS_FINALIZED, final_list_no=1)

    async def status() -> str:
        body = (await api.get("/v1/projects", headers=auth(email))).json()
        return next(p["status"] for p in body["projects"] if p["id"] == pid)

    assert await status() == "ready"
    await set_run(finished, status=RunStatus.QNA_WAITING)
    assert await status() == "clarifying"
    await set_run(finished, status=RunStatus.GENERATING_SPEC)
    assert await status() == "in_progress"
    await set_run(finished, status=RunStatus.TASKS_FINALIZED)
    assert await status() == "ready"

    other_pid = await create_project(api, email, "Second")
    draft_run = (await create_run(api, email, other_pid))["run_id"]
    await set_run(draft_run, status=RunStatus.TASKS_DRAFT, draft_list_no=1)
    async with session_scope() as db:
        await projects.touch(db, other_pid)
        await db.commit()
    card = (await api.get("/v1/projects", headers=auth(email))).json()["needs_attention"][0]
    assert (card["run_id"], card["reason"], card["text"]) == (draft_run, "task_draft", "Run 1 has a task draft to review")


# ── 13. no feedback while cards are created or reviewed ───────────────────────

async def test_feedback_rejected_in_tasks_draft_and_generating(api, monkeypatch):
    calls = fake_runner(monkeypatch, question_event())
    sid = await ready_run(api)
    await set_run(sid, status=RunStatus.TASKS_DRAFT)
    resp = await send(api, sid, feedback="more")
    assert resp.status_code == 409 and resp.json()["detail"] == "Save the task list before sending feedback."

    await set_run(sid, status=RunStatus.GENERATING_TASKS, previous_status=RunStatus.TASKS_DRAFT)
    resp = await send(api, sid, feedback="more")
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Task cards are being created. Try again when they are ready."
    assert calls == []


# ── 14. per-run lock ──────────────────────────────────────────────────────────

async def test_lock_blocks_task_actions_on_the_same_run_only(api, monkeypatch):
    fake_extractor(monkeypatch)
    busy = await ready_run(api)
    free = await ready_run(api)
    await generate(api, busy)
    card = by_key(await task_list(api, busy))["T-01"]

    async with ws.run_lock(busy):  # as if a feedback request were in progress
        for resp in (
            await api.post(f"/v1/runs/{busy}/tasks/generate", headers=auth(OWNER)),
            await finalize(api, busy),
            await patch(api, card["id"], title="x"),
            await api.delete(f"/v1/tasks/{card['id']}", headers=auth(OWNER)),
        ):
            assert resp.status_code == 409 and resp.json()["detail"] == "Another action on this run is in progress."
        assert (await generate(api, free)).status_code == 202

    await set_run(busy, status=RunStatus.GENERATING_TASKS, previous_status=RunStatus.TASKS_DRAFT)
    generating = "Task cards are being created. Try again when they are ready."
    for resp in (await patch(api, card["id"], title="x"), await api.delete(f"/v1/tasks/{card['id']}", headers=auth(OWNER))):
        assert resp.status_code == 409 and resp.json()["detail"] == generating
    await set_run(busy, status=RunStatus.TASKS_DRAFT, previous_status=None)


# ── 15. crash recovery ────────────────────────────────────────────────────────

async def test_restart_recovery_deletes_crashed_attempt(api, monkeypatch, fake_storage):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)
    await finalize(api, sid)
    await generate(api, sid)
    await finalize(api, sid)  # list 1 superseded, list 2 current
    await generate(api, sid)  # draft list 3

    # A fourth attempt crashed after inserting a card for list 4.
    await set_run(sid, status=RunStatus.GENERATING_TASKS, previous_status=RunStatus.TASKS_DRAFT, next_list_no=5)
    async with session_scope() as db:
        db.add(Task(id="crashed-card", run_id=sid, list_no=4, item_type="epic", item_key="EP-01",
                    title="left behind", position=0))
    async with session_scope() as db:
        assert await task_generation.recover_interrupted(db) >= 1

    run = await load_run(sid)
    assert run.status == RunStatus.TASKS_DRAFT and run.previous_status is None
    assert (run.messages[-1]["error_code"], run.messages[-1]["content"]) == ("interrupted", TASKS_INTERRUPTED_TEXT)
    assert await card_count(sid, 4) == 0
    assert [await card_count(sid, n) for n in (1, 2, 3)] == [7, 7, 7]

    resp = await generate(api, sid)
    assert resp.json()["list_no"] == 5
    assert (await load_run(sid)).draft_list_no == 5 and await card_count(sid) == 21


# ── 16. cancelling the job ────────────────────────────────────────────────────

async def test_cancel_generation_restores_status(api, monkeypatch):
    started = asyncio.Event()

    async def hang(chunk, sections):
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(task_generation, "_extract", hang)
    sid = await ready_run(api)
    resp = await api.post(f"/v1/runs/{sid}/tasks/generate", headers=auth(OWNER))
    assert resp.status_code == 202
    await asyncio.wait_for(started.wait(), timeout=5)
    job = ws._agent_tasks[sid]
    job.cancel()
    await asyncio.gather(job, return_exceptions=True)

    run = await load_run(sid)
    assert run.status == RunStatus.SPEC_READY and run.previous_status is None
    assert (run.messages[-1]["error_code"], run.messages[-1]["content"]) == ("interrupted", TASKS_INTERRUPTED_TEXT)
    assert await card_count(sid) == 0


# ── 17. discard draft ─────────────────────────────────────────────────────────

async def test_discard_draft(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    await generate(api, sid)

    resp = await api.delete(f"/v1/runs/{sid}/tasks/draft", headers=auth(OWNER))
    assert resp.status_code == 200 and resp.json()["status"] == "spec_ready" and resp.json()["draft_list_no"] is None
    assert await card_count(sid) == 0

    await generate(api, sid)
    await finalize(api, sid)
    saved = by_key(await task_list(api, sid, "final"))
    await set_status(api, saved["T-01"]["id"], "done")
    assert (await generate(api, sid, confirm=True)).json()["list_no"] == 3
    resp = await api.delete(f"/v1/runs/{sid}/tasks/draft", headers=auth(OWNER))
    assert resp.status_code == 200 and resp.json()["status"] == "tasks_finalized"
    after = by_key(await task_list(api, sid, "final"))
    assert after["T-01"]["status"] == "done" and after.keys() == saved.keys()

    again = await api.delete(f"/v1/runs/{sid}/tasks/draft", headers=auth(OWNER))
    assert again.status_code == 409 and again.json()["detail"] == "There is no task draft to discard."
    assert (await generate(api, sid, confirm=True)).json()["list_no"] == 4

    await api.delete(f"/v1/runs/{sid}/tasks/draft", headers=auth(OWNER))
    fake_runner(monkeypatch, question_event())
    resp = await send(api, sid, feedback="Change the booking rules")
    assert resp.status_code == 200 and resp.json()["status"] == "qna_waiting"
