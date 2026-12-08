"""Tests for the feedback-round fix, run setup edits, story points, delay and priorities."""
import json
from datetime import date

from app.db.models import RunStatus, Task
from app.services import workflow_service as ws
from app.services.scheduler import schedule
from tests.support import (
    DONE,
    auth,
    create_project,
    create_run,
    fake_models,
    intent,
    question,
    question_event,
    requires_db,
)
from tests.test_projects_runs_chat import fake_runner, load_run, wait_agents
from tests.test_projects_runs_chat import send as chat_send
from tests.test_task_cards import (
    by_key,
    fake_extractor,
    finalize,
    generate,
    item,
    patch,
    ready_run,
    set_run,
    task_list,
)

pytestmark = requires_db

OWNER = "tasks-owner@example.com"  # ready_run's owner
OTHER = "points-other@example.com"


# ── helpers ───────────────────────────────────────────────────────────────────

async def send(api, run_id: str, **data):
    return await chat_send(api, run_id, OWNER, **data)


async def first_message(api, run_id: str, **data):
    return await send(api, run_id, message="Build a clinic app", target_end_date="2099-12-31", **data)


async def patch_run(api, run_id: str, email: str = OWNER, **body):
    return await api.patch(f"/v1/runs/{run_id}", json=body, headers=auth(email))


async def get_run(api, run_id: str) -> dict:
    return (await api.get(f"/v1/runs/{run_id}", headers=auth(OWNER))).json()


async def stage_one_ready(api, monkeypatch, pick_my_brain: list[str], intents: list[str] | None = None):
    """A run through stage 1 (one question, answered "A0") to spec_ready; returns (run_id, models)."""
    models = fake_models(monkeypatch, pick_my_brain, intents=intents)
    project_id = await create_project(api, OWNER)
    sid = (await create_run(api, OWNER, project_id))["run_id"]
    await first_message(api, sid)
    await send(api, sid, answer="A0")
    await wait_agents(sid)
    assert (await load_run(sid)).status == RunStatus.SPEC_READY
    return sid, models


def stage_kinds(run, stage_no: int) -> list[str]:
    return [message["kind"] for message in run.messages if message["stage_no"] == stage_no]


def request_text(request) -> str:
    return "".join(part.text or "" for content in request.contents for part in content.parts or [])


# ── Part 3: feedback round with follow-up questions ───────────────────────────

async def test_feedback_follow_up_then_just_generate(api, monkeypatch, fake_storage):
    sid, _ = await stage_one_ready(
        api, monkeypatch, [question("Q0?"), DONE, question("F0?")],
        intents=[intent("A0"), intent(doc_edit=True), intent(stop_interview=True)],
    )
    resp = await send(api, sid, feedback="Use PostgreSQL")
    assert resp.json()["status"] == "qna_waiting" and resp.json()["question"]["content"] == "F0?"

    resp = await send(api, sid, answer="just generate")
    assert resp.json()["status"] == "generating_spec"
    await wait_agents(sid)

    run = await load_run(sid)
    assert run.status == RunStatus.SPEC_READY and run.current_stage_no == 2
    # The reply entry echoes F0 being left out of scope, since no question follows to show it.
    assert stage_kinds(run, 2) == ["feedback", "question", "answer", "reply", "output"]
    assert run.messages[-1]["documents"] == [{"doc": "hld", "version": 2}]


async def test_feedback_two_follow_ups_answered(api, monkeypatch, fake_storage):
    sid, _ = await stage_one_ready(api, monkeypatch, [question("Q0?"), DONE, question("F0?"), question("F1?"), DONE])
    assert (await send(api, sid, feedback="Use PostgreSQL")).json()["status"] == "qna_waiting"
    assert (await send(api, sid, answer="B0")).json()["status"] == "qna_waiting"
    assert (await send(api, sid, answer="B1")).json()["status"] == "generating_spec"
    await wait_agents(sid)

    run = await load_run(sid)
    assert run.status == RunStatus.SPEC_READY and run.current_stage_no == 2
    assert stage_kinds(run, 2) == ["feedback"] + ["question", "answer"] * 3 + ["output"]


async def test_second_feedback_round_starts_from_every_answer(api, monkeypatch, fake_storage):
    sid, models = await stage_one_ready(
        api, monkeypatch, [question("Q0?"), DONE, question("F0?"), DONE, question("G0?"), DONE]
    )
    await send(api, sid, feedback="First change")
    await send(api, sid, answer="B0")
    await wait_agents(sid)
    await send(api, sid, feedback="Second change")
    second_round_first_call = request_text(models["pick_my_brain"].requests[-1])
    await send(api, sid, answer="C0")
    await wait_agents(sid)

    assert '"A0"' in second_round_first_call and '"B0"' in second_round_first_call
    run = await load_run(sid)
    assert run.status == RunStatus.SPEC_READY and run.current_stage_no == 3


# ── Part 1: PATCH /runs/{id} ──────────────────────────────────────────────────

async def test_patch_run_changes_only_sent_fields(api):
    sid = await ready_run(api)
    await set_run(sid, note="Old note")

    resp = await patch_run(api, sid, note="  Adds saved payment methods ", target_end_date="2026-12-15")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["note"], body["start_date"], body["target_end_date"]) == (
        "Adds saved payment methods", "2026-10-12", "2026-12-15",
    )
    assert body["hours_per_point"] == 8

    assert (await patch_run(api, sid, note="")).json()["note"] is None
    assert (await patch_run(api, sid, hours_per_point=4)).json()["hours_per_point"] == 4


async def test_patch_run_validation_saves_nothing(api):
    sid = await ready_run(api)  # 2026-10-12 to 2026-10-30
    for body in (
        {"target_end_date": "2026-10-11"},
        {"start_date": "2026-10-31"},
        {"start_date": "2026-11-10", "target_end_date": "2026-11-09", "note": "x"},
        {"note": "x" * 201},
        {"start_date": None},
        {"hours_per_point": 0},
        {"hours_per_point": -1},
        {"hours_per_point": 41},
        {"hours_per_point": None},
    ):
        assert (await patch_run(api, sid, **body)).status_code == 422, body

    reversed_dates = (await patch_run(api, sid, target_end_date="2026-10-11")).json()["detail"][0]
    assert reversed_dates["loc"] == ["body", "target_end_date"]
    assert reversed_dates["msg"] == "Value error, target_end_date must be on or after start_date"
    assert (await patch_run(api, sid, note="x" * 201)).json()["detail"][0]["type"] == "string_too_long"
    run = await load_run(sid)
    assert (run.start_date, run.target_end_date, run.note, run.hours_per_point) == (
        date(2026, 10, 12), date(2026, 10, 30), None, 8,
    )


async def test_patch_run_created_other_user_and_lock(api):
    project_id = await create_project(api, OWNER)
    new = (await create_run(api, OWNER, project_id))["run_id"]
    resp = await patch_run(api, new, note="x")
    assert resp.status_code == 409 and resp.json()["detail"] == "The setup of a new run is sent with its first message."

    sid = await ready_run(api)
    assert (await patch_run(api, sid, OTHER, note="x")).status_code == 404
    async with ws.run_lock(sid):
        resp = await patch_run(api, sid, note="x")
    assert resp.status_code == 409 and resp.json()["detail"] == "Another action on this run is in progress."


async def test_patch_run_by_status(api, monkeypatch):
    fake_extractor(monkeypatch)
    sid = await ready_run(api)
    for run_status in (RunStatus.QNA_RUNNING, RunStatus.GENERATING_SPEC, RunStatus.GENERATING_TASKS):
        await set_run(sid, status=run_status)
        busy = await patch_run(api, sid, note="x")
        message = await send(api, sid, feedback="more")
        assert busy.status_code == message.status_code == 409
        assert busy.json()["detail"] == message.json()["detail"]
    await set_run(sid, status=RunStatus.QNA_WAITING)
    resp = await patch_run(api, sid, note="x")
    assert resp.status_code == 409 and resp.json()["detail"] == "Run is waiting for an answer."

    for run_status in (RunStatus.SPEC_READY, RunStatus.FAILED):
        await set_run(sid, status=run_status)
        assert (await patch_run(api, sid, note=run_status.value)).status_code == 200

    await set_run(sid, status=RunStatus.SPEC_READY)
    await generate(api, sid)
    draft = await task_list(api, sid)
    resp = await patch_run(api, sid, target_end_date="2026-10-13")
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Save or discard the task list before changing the run's setup."
    assert await task_list(api, sid) == draft
    assert (await load_run(sid)).target_end_date == date(2026, 10, 30)

    # A saved list keeps its dates; its delay is computed against the new end date.
    await finalize(api, sid)
    saved = by_key(await task_list(api, sid, "final"))
    assert saved["T-03"]["planned_end"] == "2026-10-14"  # the list's last day
    resp = await patch_run(api, sid, target_end_date="2026-10-13")
    assert resp.status_code == 200
    after = await task_list(api, sid, "final")
    assert by_key(after) == saved
    assert (after["schedule_overflow"], after["overflow_working_days"]) == (True, 1)


# ── Part 2: story points ──────────────────────────────────────────────────────

async def test_generation_points_on_leaves_only(api, monkeypatch):
    fake_extractor(monkeypatch, [
        item("EP-01", "epic", None, estimate=9),
        item("US-01", "story", "EP-01", estimate=5),            # parent: dropped
        item("T-01", "task", "US-01", estimate=2.55),
        item("T-02", "task", "US-01", estimate=4),              # parent: dropped
        item("ST-01", "subtask", "T-02"),                       # missing → 1
        item("ST-02", "subtask", "T-02", estimate=-2),          # negative → 1
        item("US-02", "story", "EP-01", estimate=3.04),         # story with no tasks: a leaf
        item("US-03", "story", "EP-01", estimate=250),          # capped at 100
    ])
    sid = await ready_run(api)
    await generate(api, sid)

    cards = by_key(await task_list(api, sid))
    points = {key: (card["estimate"], card["estimate_unit"]) for key, card in cards.items()}
    assert points == {
        "EP-01": (None, None), "US-01": (None, None), "T-01": (2.6, "points"), "T-02": (None, None),
        "ST-01": (1, "points"), "ST-02": (1, "points"), "US-02": (3.0, "points"), "US-03": (100, "points"),
    }


async def test_pm_agent_gets_delivery_window(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE], plan=["hld", "project_management"])
    project_id = await create_project(api, OWNER)
    sid = (await create_run(api, OWNER, project_id))["run_id"]
    await send(
        api, sid, message="Build a clinic app", start_date="2026-11-02", target_end_date="2026-12-15",
        hours_per_point="4",
    )
    await wait_agents(sid)

    pm_input = json.loads(request_text(models["project_management"].requests[0]))
    assert pm_input["delivery"] == {
        "start_date": "2026-11-02", "target_end_date": "2026-12-15", "working_days": 32,
        "hours_per_point": 4, "hours_per_day": 8,
    }
    for name in ("hld", "pick_my_brain", "requirements_builder", "judge"):
        assert all('"delivery"' not in request_text(request) for request in models[name].requests), name


def test_scheduler_points_and_story_leaves():
    def card(key, item_type, parent=None, position=0, estimate=None):
        return Task(id=key, item_type=item_type, parent_id=parent, position=position, estimate=estimate, depends_on=[])

    monday = date(2026, 11, 2)
    cards = [card("E", "epic"), card("S", "story", "E", 0), card("T", "task", "S", 0, 3), card("L", "story", "E", 1, 5)]
    assert schedule(cards, monday, date(2026, 11, 6), 8) == (False, 0)
    assert cards[2].planned_end == date(2026, 11, 4)               # 3 working days
    assert (cards[3].planned_start, cards[3].planned_end) == (monday, date(2026, 11, 6))  # leaf story
    assert cards[1].planned_start is None

    assert schedule(cards, monday, date(2026, 11, 3), 4) == (True, 1)
    assert cards[2].planned_end == date(2026, 11, 3)               # 3 × 4 h → 2 working days
    assert cards[3].planned_end == date(2026, 11, 4)               # the story sets the delay


async def test_delay_warning(api, monkeypatch):
    fake_extractor(monkeypatch, [item("EP-01", "epic", None), item("US-01", "story", "EP-01", estimate=32)],
                   [item("EP-01", "epic", None), item("US-01", "story", "EP-01", estimate=40)])
    sid = await ready_run(api)
    await set_run(sid, start_date=date(2026, 11, 2), target_end_date=date(2026, 12, 15))

    await generate(api, sid)
    run = await load_run(sid)
    assert run.messages[-1]["content"] == "2 task cards are ready" and "projected_end" not in run.messages[-1]
    assert (await task_list(api, sid))["overflow_working_days"] == 0

    await generate(api, sid)
    run = await load_run(sid)
    entry = run.messages[-1]
    assert entry["content"] == (
        "2 task cards are ready. This plan needs about 8 more working days than the time set: "
        "it would finish on 2026-12-25 instead of 2026-12-15."
    )
    assert (entry["overflow_working_days"], entry["projected_end"]) == (8, "2026-12-25")
    assert ((await get_run(api, sid))["overflow_working_days"], run.schedule_overflow) == (8, True)
    body = await task_list(api, sid)
    assert (body["overflow_working_days"], body["summary"]["planned_end"]) == (8, "2026-12-25")

    story = by_key(body)["US-01"]
    await patch(api, story["id"], estimate=32)
    run_out = await get_run(api, sid)
    assert (run_out["schedule_overflow"], run_out["overflow_working_days"]) == (False, 0)
    assert (await task_list(api, sid))["overflow_working_days"] == 0
    assert (await load_run(sid)).messages[-1] == entry

    await patch(api, story["id"], estimate=40)
    await finalize(api, sid)
    run_out = await get_run(api, sid)
    assert (run_out["schedule_overflow"], run_out["overflow_working_days"]) == (False, 0)
    final = await task_list(api, sid, "final")
    assert (final["schedule_overflow"], final["overflow_working_days"]) == (True, 8)


async def test_first_message_hours_per_point(api, monkeypatch, fake_storage):
    fake_models(monkeypatch, [question("Q0?")])
    project_id = await create_project(api, OWNER)
    four, default, invalid = [(await create_run(api, OWNER, project_id))["run_id"] for _ in range(3)]

    assert (await first_message(api, four, hours_per_point="4")).status_code == 200
    assert (await first_message(api, default)).status_code == 200
    resp = await first_message(api, invalid, hours_per_point="0")
    assert resp.status_code == 422 and resp.json()["detail"][0]["loc"] == ["body", "hours_per_point"]
    assert (await load_run(invalid)).status == RunStatus.CREATED

    assert (await get_run(api, four))["hours_per_point"] == 4
    assert (await get_run(api, default))["hours_per_point"] == 8

    resp = await send(api, four, answer="A0", hours_per_point="2")
    assert resp.status_code == 409 and resp.json()["detail"] == "Run is waiting for an answer."
    calls = fake_runner(monkeypatch, question_event())
    await set_run(default, status=RunStatus.SPEC_READY)
    resp = await send(api, default, feedback="more", hours_per_point="2")
    assert resp.status_code == 409 and calls == []
    assert [(await load_run(run_id)).hours_per_point for run_id in (four, default)] == [4, 8]


# Totals of the frontend's example plan (frontend/src/test/tasks.ts); the two tasks directly under its epic are leaf stories here.
EXAMPLE_ITEMS = [
    item("EP-01", "epic", None),
    item("US-01", "story", "EP-01"),
    item("T-01", "task", "US-01"),
    item("ST-01", "subtask", "T-01", estimate=1),
    item("ST-02", "subtask", "T-01", estimate=2),
    item("T-02", "task", "US-01", estimate=2),
    item("US-02", "story", "EP-01", estimate=3),
    item("US-03", "story", "EP-01", estimate=5),
    item("US-04", "story", "EP-01", estimate=2),
    item("US-05", "story", "EP-01", estimate=2),
]


async def test_estimate_totals(api, monkeypatch):
    fake_extractor(monkeypatch, EXAMPLE_ITEMS)
    sid = await ready_run(api)
    await generate(api, sid)
    cards = by_key(await task_list(api, sid))
    totals = {key: (card["estimate"], card["estimate_total"]) for key, card in cards.items()}
    assert totals["T-01"] == (None, 3) and totals["US-01"] == (None, 5) and totals["EP-01"] == (None, 17)
    assert totals["ST-01"] == (1, None) and totals["US-02"] == (3, None)


async def test_patch_estimate_rules(api, monkeypatch):
    fake_extractor(monkeypatch, EXAMPLE_ITEMS + [item("EP-02", "epic", None), item("US-06", "story", "EP-02", estimate=1)])
    sid = await ready_run(api)
    await generate(api, sid)
    cards = by_key(await task_list(api, sid))
    ids = {key: card["id"] for key, card in cards.items()}

    for key, value in (("US-01", 3), ("EP-01", 3), ("T-02", 101), ("T-02", -1)):
        assert (await patch(api, ids[key], estimate=value)).status_code == 422, key
    parent = await patch(api, ids["T-01"], estimate=3)
    assert parent.json()["detail"] == "Only items with nothing under them have an estimate."
    assert (await patch(api, ids["T-02"], estimate=2.55)).json()["estimate"] == 2.6
    assert (await patch(api, ids["T-02"], estimate=2.5)).json()["estimate"] == 2.5

    # Moving a task under a leaf story clears the story's estimate.
    await patch(api, ids["T-02"], parent_id=ids["US-02"])
    after = by_key(await task_list(api, sid))
    assert (after["US-02"]["estimate"], after["US-02"]["estimate_unit"], after["US-02"]["estimate_total"]) == (
        None, None, 2.5,
    )
    # Moving the last task out of a story leaves it with no estimate (0 points), scheduled for 1 working day.
    await patch(api, ids["T-02"], parent_id=ids["US-03"])
    after = by_key(await task_list(api, sid))
    assert (after["US-02"]["estimate"], after["US-02"]["estimate_unit"]) == (None, None)
    assert after["US-02"]["planned_start"] == after["US-02"]["planned_end"]

    # Deleting the last sub-task of a task does the same.
    await api.delete(f"/v1/tasks/{ids['ST-02']}", headers=auth(OWNER))
    await api.delete(f"/v1/tasks/{ids['ST-01']}", headers=auth(OWNER))
    assert by_key(await task_list(api, sid))["T-01"]["estimate"] is None

    # Deleting an epic's last story leaves the epic without an estimate and a total of 0.
    await api.delete(f"/v1/tasks/{ids['US-06']}", headers=auth(OWNER))
    epic = by_key(await task_list(api, sid))["EP-02"]
    assert (epic["estimate"], epic["estimate_total"]) == (None, 0)

    # Clearing a leaf's estimate: 0 in its story's total, scheduled for 1 working day.
    assert (await patch(api, ids["T-01"], estimate=1)).json()["estimate"] == 1
    leaf = await patch(api, ids["T-01"], estimate=None)
    assert leaf.status_code == 200 and (leaf.json()["estimate"], leaf.json()["estimate_unit"]) == (None, None)
    after = by_key(await task_list(api, sid))
    assert after["US-01"]["estimate_total"] == 0
    assert after["T-01"]["planned_start"] == after["T-01"]["planned_end"]


# ── Part 4: priorities ────────────────────────────────────────────────────────

async def test_generation_priorities(api, monkeypatch):
    fake_extractor(monkeypatch, [
        item("EP-01", "epic", None, priority="High"),
        item("US-01", "story", "EP-01", priority="high"),
        item("T-01", "task", "US-01"),
        item("ST-01", "subtask", "T-01"),
        item("T-02", "task", "US-01", priority="low"),
        item("ST-02", "subtask", "T-02"),
        item("US-02", "story", "EP-01", priority=" CRITICAL "),
        item("US-03", "story", "EP-01", priority="P1"),
        item("US-04", "story", "EP-01"),
        item("T-03", "task", "US-04"),
    ])
    warnings = []
    monkeypatch.setattr(
        "app.services.task_generation.logger.warning", lambda event, **kw: warnings.append((event, kw))
    )
    sid = await ready_run(api)
    await generate(api, sid)

    priorities = {key: card["priority"] for key, card in by_key(await task_list(api, sid)).items()}
    assert priorities == {
        "EP-01": "high", "US-01": "high", "T-01": "high", "ST-01": "high", "T-02": "low", "ST-02": "low",
        "US-02": "highest", "US-03": None, "US-04": None, "T-03": None,
    }
    assert ("tasks.unknown_priority", {"item_key": "US-03", "priority": "P1"}) in warnings


async def test_patch_priority(api, monkeypatch):
    fake_extractor(monkeypatch, [
        item("EP-01", "epic", None), item("US-01", "story", "EP-01", priority="high"), item("T-01", "task", "US-01"),
    ])
    sid = await ready_run(api)
    await generate(api, sid)
    ids = {key: card["id"] for key, card in by_key(await task_list(api, sid)).items()}

    assert (await patch(api, ids["EP-01"], priority="lowest")).json()["priority"] == "lowest"
    assert (await patch(api, ids["EP-01"], priority=None)).json()["priority"] is None
    for value in ("High", "urgent"):
        assert (await patch(api, ids["T-01"], priority=value)).status_code == 422
    await patch(api, ids["US-01"], priority="low")
    assert by_key(await task_list(api, sid))["T-01"]["priority"] == "high"
