"""Tests for checking, reading and storing uploads, in the first request and in Request Changes."""
import io

import docx
import litellm
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches
from fastapi import HTTPException, UploadFile
from pypdf import PdfReader, PdfWriter

from app.core.user_errors import is_request_refused, may_be_caused_by_files
from app.db.base import utcnow
from app.db.models import FailedStep, Run, RunStatus
from app.db.session import session_scope
from app.orchestrator import orchestrator as orch
from app.repositories import runs
from app.schemas.messages import FILES_UNREADABLE, make_request_entry
from app.services import uploads
from app.services.uploads import read_uploads, store_uploads
from app.services.workflow_service import FILES_ONLY_FEEDBACK
from tests.support import DONE, fake_models, intent, question, requires_db, text_pdf
from tests.test_persistence import docx_with_image, png_bytes
from tests.test_projects_runs_chat import OWNER, load_run, make_run, send, wait_agents
from tests.test_reply_handling import inputs, ready
from tests.test_xlsx_text import with_media, workbook_bytes

IMAGES = {"image1.png": b"png", "image2.jpg": b"jpg"}
ERROR_FIELDS = {"model": "m", "llm_provider": "openai"}
PHOTO = ("files", ("photo.png", b"png", "image/png"))
CHANGE_UNREADABLE = "send the change without them."


def upload(name: str, raw: bytes) -> UploadFile:
    return UploadFile(io.BytesIO(raw), filename=name)


def pdf_file(name: str, raw: bytes) -> tuple:
    return "files", (name, raw, "application/pdf")


def locked_pdf() -> bytes:
    writer = PdfWriter(PdfReader(io.BytesIO(text_pdf("Secret"))))
    writer.encrypt("password")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def scanned_pdf() -> bytes:
    """A page without a text layer."""
    return text_pdf("")


def docx_with_fields() -> bytes:
    """A paragraph, a filled-in field and a table row that is itself in a field."""
    document = docx.Document()
    document.add_paragraph("Project form")
    field = f'<w:sdt {nsdecls("w")}><w:sdtContent>{{}}</w:sdtContent></w:sdt>'
    document.element.body.insert(1, parse_xml(field.format("<w:p><w:r><w:t>Clinic booking</w:t></w:r></w:p>")))
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Owner"
    table._tbl.append(parse_xml(field.format("<w:tr><w:tc><w:p><w:r><w:t>Reception</w:t></w:r></w:p></w:tc></w:tr>")))
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def docx_file() -> tuple:
    """brd.docx: the text "Requirements with a diagram" and a picture."""
    return "files", ("brd.docx", docx_with_image(), "application/octet-stream")


def reader_fails_on_files(monkeypatch, models: dict, error: Exception) -> list[int]:
    """The doc_reader model raises `error`; returns a list with the number of pictures and PDFs of each call."""
    sent: list[int] = []
    original = type(models["doc_reader"]).generate_content_async

    async def generate(self, llm_request, stream=False):
        if self is models["doc_reader"]:
            sent.append(sum(1 for c in llm_request.contents for p in c.parts if p.inline_data))
            raise error
        async for response in original(self, llm_request, stream):
            yield response

    monkeypatch.setattr(type(models["doc_reader"]), "generate_content_async", generate)
    return sent


def docx_with_only_a_picture() -> bytes:
    document = docx.Document()
    document.add_picture(io.BytesIO(png_bytes()))
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


async def refusal(*files: UploadFile) -> str:
    with pytest.raises(HTTPException) as refused:
        await read_uploads(list(files))
    assert refused.value.status_code == 400
    return refused.value.detail


@pytest.fixture
def text_only(monkeypatch) -> None:
    """A model that isn't known to read PDFs or pictures."""
    monkeypatch.setattr(uploads, "supports_pdf", lambda: False)
    monkeypatch.setattr(orch, "supports_images", lambda: False)


# ── 1. checks ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("name", "raw", "reason"), [
    ("plan.doc", b"x", uploads.OLD_WORD),
    ("logo.bmp", b"x", uploads.UNSUPPORTED),
    ("prod.env", b"KEY=1", uploads.UNSUPPORTED),
    ("no-extension", b"x", uploads.UNSUPPORTED),
    ("notes.txt", b"", uploads.EMPTY),
    ("notes.txt", b" \n", uploads.EMPTY),
    ("notes.txt", b"a\0b", uploads.NOT_TEXT),
    ("brd.docx", b"not a document", uploads.DAMAGED),
    ("brd.docx", uploads.OLE_SIGNATURE + b"x", uploads.PROTECTED_OR_OLD),
    ("scope.xlsx", b"not a workbook", uploads.DAMAGED),
    ("scope.xlsx", workbook_bytes({"Sheet1": []}), uploads.NOTHING_READABLE),
    ("spec.pdf", b"%PDF-1.4 fake", uploads.DAMAGED),
    ("spec.pdf", locked_pdf(), uploads.PASSWORD_PROTECTED),
])
async def test_unusable_file_is_named_with_its_reason(name, raw, reason):
    assert await refusal(upload(name, raw)) == f"These files can't be used: {name} ({reason})."


async def test_every_unusable_file_is_listed_at_once():
    detail = await refusal(upload("plan.doc", b"x"), upload("ok.txt", b"fine"), upload("empty.md", b""))
    assert "plan.doc" in detail and "empty.md" in detail and "ok.txt" not in detail


async def test_size_limit_per_file_and_in_total(monkeypatch):
    monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", 10)
    assert uploads.TOO_LARGE in await refusal(upload("big.txt", b"x" * 11))
    assert "too large together" in await refusal(upload("a.txt", b"x" * 6), upload("b.txt", b"x" * 6))
    assert len(await read_uploads([upload("a.txt", b"x" * 5), upload("b.txt", b"x" * 5)])) == 2


async def test_files_are_checked_against_the_model(monkeypatch, text_only):
    assert uploads.SCANNED_PDF in await refusal(upload("scan.pdf", scanned_pdf()))
    assert len(await read_uploads([upload("spec.pdf", text_pdf("Hours")), upload("photo.png", b"png")])) == 2

    monkeypatch.setattr(uploads, "known_without_images", lambda: True)
    assert uploads.MODEL_WITHOUT_IMAGES in await refusal(upload("photo.png", b"png"))


@pytest.mark.parametrize("name", ["demo.docx", "demo.xlsx"])
async def test_document_with_only_pictures(monkeypatch, fake_storage, text_only, name):
    raw = docx_with_only_a_picture() if name.endswith(".docx") else with_media(workbook_bytes({"Sheet1": []}), IMAGES)

    # A model LiteLLM doesn't know gets the pictures.
    stored = await store_uploads(await read_uploads([upload(name, raw)]), OWNER, "p", "s")
    pictures = [entry for entry in stored.file_keys if "key" in entry]
    assert pictures and all(entry["standalone"] for entry in pictures)
    assert (stored.text, stored.unread_images) == ("", [])

    monkeypatch.setattr(uploads, "known_without_images", lambda: True)
    assert await refusal(upload(name, raw)) == f"These files can't be used: {name} ({uploads.ONLY_PICTURES})."


async def test_scanned_pdf_is_accepted_when_the_model_reads_pdfs(monkeypatch):
    monkeypatch.setattr(uploads, "supports_pdf", lambda: True)
    assert len(await read_uploads([upload("scan.pdf", scanned_pdf())])) == 1


# ── 2. text ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
async def test_text_files_in_common_encodings(encoding):
    [file] = await read_uploads([upload("notes.csv", "Price: 50€ at the café".encode(encoding))])
    assert file.text == "Price: 50€ at the café"


async def test_word_fields_are_read_in_order():
    [file] = await read_uploads([upload("form.docx", docx_with_fields())])
    assert file.text.split("\n") == ["Project form", "Clinic booking", "Owner | ", "Reception", ""]


async def test_word_lines_and_tabs_do_not_join_words():
    document = docx.Document()
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.tab_stops.add_tab_stop(Inches(2))
    run = paragraph.add_run("Na")
    paragraph.add_run("me\tRole\nOwner")  # python-docx writes these as w:tab and w:br
    assert run.text == "Na"
    cell = document.add_table(rows=1, cols=1).cell(0, 0)
    cell.text = "Login"
    cell.add_paragraph("Logout")
    buf = io.BytesIO()
    document.save(buf)

    [file] = await read_uploads([upload("brd.docx", buf.getvalue())])

    assert file.text.split("\n") == ["Name Role", "Owner", "Login Logout", ""]


# ── 3. storing ────────────────────────────────────────────────────────────────

async def test_workbook_is_stored_with_its_text_and_images(fake_storage):
    raw = with_media(workbook_bytes({"Features": [["Login", "Must have"]]}), IMAGES)

    stored = await store_uploads(await read_uploads([upload("Scope.XLSX", raw)]), OWNER, "p", "s")

    folder = f"{OWNER}/p/s/uploads"
    assert stored.attachments == [{"name": "Scope.XLSX", "storage_key": f"{folder}/Scope.XLSX"}]
    assert fake_storage.files[f"{folder}/Scope.XLSX"][0] == raw
    assert "Login | Must have" in stored.text
    assert stored.file_keys == [
        {"text": "[Images from Excel workbook 'Scope.XLSX']", "standalone": False},
        {"key": f"{folder}/Scope.XLSX-images/image-1.png", "mime_type": "image/png", "name": "Scope.XLSX", "standalone": False},
        {"key": f"{folder}/Scope.XLSX-images/image-2.jpg", "mime_type": "image/jpeg", "name": "Scope.XLSX", "standalone": False},
    ]
    assert stored.unread_images == []


async def test_document_images_are_reported_when_the_model_cannot_read_them(fake_storage, monkeypatch):
    monkeypatch.setattr(uploads, "known_without_images", lambda: True)
    raw = with_media(workbook_bytes({"A": [["x"]]}), IMAGES)
    stored = await store_uploads(await read_uploads([upload("scope.xlsx", raw)]), OWNER, "p", "s")
    assert (stored.file_keys, stored.unread_images) == ([], ["scope.xlsx"])


@pytest.mark.parametrize("without_images", [True, False])
@pytest.mark.parametrize("name", ["brd.docx", "scope.xlsx"])
async def test_documents_with_too_large_images_are_reported_once(fake_storage, monkeypatch, name, without_images):
    monkeypatch.setattr(uploads, "known_without_images", lambda: without_images)
    monkeypatch.setattr(uploads, "MAX_EMBEDDED_IMAGE_BYTES", 10)
    workbook = with_media(workbook_bytes({"A": [["x"]]}), {"small.png": b"png", "large.png": b"x" * 11})
    raw = docx_with_image() if name == "brd.docx" else workbook

    stored = await store_uploads(await read_uploads([upload(name, raw)]), OWNER, "p", "s")

    assert stored.unread_images == [name]
    images_sent = sum(1 for entry in stored.file_keys if "key" in entry)
    assert images_sent == (1 if name == "scope.xlsx" and not without_images else 0)


async def test_same_name_twice_in_one_message_keeps_both(fake_storage):
    files = [upload("a.txt", b"one"), upload("a.txt", b"two")]
    stored = await store_uploads(await read_uploads(files), OWNER, "p", "s")
    assert [a["storage_key"].rsplit("/", 1)[-1] for a in stored.attachments] == ["a.txt", "a-2.txt"]


# ── 4. in a run ───────────────────────────────────────────────────────────────

@requires_db
@pytest.mark.parametrize(("status", "field"), [(RunStatus.CREATED, "message"), (RunStatus.SPEC_READY, "feedback")])
async def test_refused_files_leave_the_run_as_it_was(api, monkeypatch, status, field):
    if status == RunStatus.CREATED:
        sid = (await make_run(api))["run_id"]
    else:
        sid, _ = await ready(api, monkeypatch, [DONE], [intent()])
    before = await load_run(sid)

    resp = await api.post(
        f"/v1/runs/{sid}/messages",
        data={field: "Build it", **({"target_end_date": "2099-12-31"} if status == RunStatus.CREATED else {})},
        files=[("files", ("plan.doc", b"x", "application/msword"))],
        headers={"Authorization": f"Bearer {OWNER}"},
    )

    assert (resp.status_code, resp.json()["detail"]) == (400, f"These files can't be used: plan.doc ({uploads.OLD_WORD}).")
    after = await load_run(sid)
    assert (after.status, after.messages) == (status, before.messages)


@requires_db
async def test_request_changes_reads_its_own_pdf_only(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE, DONE], doc_text="Text read by the model")
    sid = (await make_run(api))["run_id"]
    first, second = text_pdf("First"), text_pdf("Second")
    await send(api, sid, message="Build it", files=[pdf_file("brd.pdf", first)])
    await wait_agents(sid)
    calls_before = models["doc_reader"].calls

    resp = await send(api, sid, feedback="Follow the attached document", files=[pdf_file("brd.pdf", second)])
    assert resp.json()["status"] == "generating_spec", resp.text
    await wait_agents(sid)

    assert models["doc_reader"].calls == calls_before + 1
    sent = [p.inline_data.data for c in models["doc_reader"].requests[-1].contents for p in c.parts if p.inline_data]
    assert sent == [second]
    for agent in ("pick_my_brain", "requirements_builder"):
        request = inputs(models[agent])[-1]["original_request"]
        assert "UPLOADED DOCUMENT CONTENT:\nText read by the model" in request and "Follow the attached document" in request
    # The agent that rewrites the document gets the PDF's text too, not only the requirements made from it.
    assert "UPLOADED DOCUMENT CONTENT:\nText read by the model" in inputs(models["hld"])[-1]["feedback_context"]

    # Same file name, both kept.
    stored = {key.split("/uploads/")[1]: data for key, (data, _) in fake_storage.files.items() if "/uploads/" in key}
    assert stored == {"brd.pdf": first, "change-1/brd.pdf": second}

    # A later change without files reads none again.
    await send(api, sid, feedback="Make the HLD shorter")
    await wait_agents(sid)
    assert models["doc_reader"].calls == calls_before + 1


@requires_db
async def test_change_with_only_a_file(api, monkeypatch, fake_storage):
    sid, models = await ready(api, monkeypatch, [DONE, DONE], [intent()])

    await send(api, sid, feedback="", files=[("files", ("change.txt", b"Add Redis", "text/plain"))])
    await wait_agents(sid)

    run = await load_run(sid)
    [entry] = [m for m in run.messages if m["kind"] == "feedback"]
    assert (run.status, entry["content"], entry["attachments"][0]["name"]) == (RunStatus.SPEC_READY, "", "change.txt")
    # The feedback check reads only the text, so it gets the standard sentence; the agent gets the file as well.
    checked = [call["answer"] for call in inputs(models["answer_intent"])]
    assert FILES_ONLY_FEEDBACK in checked
    context = inputs(models["hld"])[-1]["feedback_context"]
    assert FILES_ONLY_FEEDBACK in context and "Add Redis" in context


@requires_db
async def test_change_without_text_or_files_is_refused(api, monkeypatch, fake_storage):
    sid, _ = await ready(api, monkeypatch, [DONE], [intent()])
    assert (await send(api, sid, feedback="  ")).status_code == 409


@requires_db
@pytest.mark.parametrize("refused", [True, False])
async def test_run_fails_and_names_the_files_the_model_could_not_read(api, monkeypatch, refused):
    models = fake_models(monkeypatch, [question("Which database?")], doc_text=" ")
    if refused:
        async def refuse(self, llm_request, stream=False):
            if self is models["doc_reader"]:
                raise litellm.BadRequestError("no images", model="m", llm_provider="openai")
            yield

        monkeypatch.setattr(type(models["doc_reader"]), "generate_content_async", refuse)
    sid = (await make_run(api))["run_id"]

    resp = await send(api, sid, message="Build it", files=[pdf_file("scan.pdf", text_pdf("x")), ("files", ("photo.png", b"png", "image/png"))])

    assert resp.json()["status"] == "failed"
    entry = (await load_run(sid)).messages[-1]
    assert (entry["kind"], entry["error_code"]) == ("error", FILES_UNREADABLE)
    assert "scan.pdf, photo.png" in entry["content"]
    assert models["pick_my_brain"].calls == 0


@requires_db
async def test_error_leaves_out_a_pdf_velora_read_itself(api, monkeypatch, fake_storage, text_only):
    fake_models(monkeypatch, [question("Which database?")], doc_text=" ")
    monkeypatch.setattr(orch, "supports_pdf", lambda: False)
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build it", files=[pdf_file("spec.pdf", text_pdf("Hours")), ("files", ("photo.png", b"png", "image/png"))])
    content = (await load_run(sid)).messages[-1]["content"]
    assert "photo.png" in content and "spec.pdf" not in content


@requires_db
async def test_document_pictures_are_read_by_a_model_litellm_does_not_list(api, monkeypatch, fake_storage, text_only):
    models = fake_models(monkeypatch, [question("Which database?"), question("Which cloud?")], doc_text="A login flow")
    sid = (await make_run(api))["run_id"]

    await send(api, sid, message="Build it", files=[docx_file()])
    await send(api, sid, answer="Postgres")

    assert models["doc_reader"].calls == 1  # the answer doesn't send the picture again
    request = inputs(models["pick_my_brain"])[-1]["original_request"]
    assert "A login flow" in request and "Requirements with a diagram" in request
    messages = (await load_run(sid)).messages
    assert messages[-1]["content"] == "Which cloud?" and "unread_images" not in messages[0]


@requires_db
@pytest.mark.parametrize("error", [
    litellm.BadRequestError("Model does not support images", **ERROR_FIELDS),
    litellm.InternalServerError("image input is not supported", **ERROR_FIELDS),
    litellm.ContextWindowExceededError("too long", **ERROR_FIELDS),
    None,  # an empty reply
])
async def test_run_continues_with_the_text_when_the_model_refuses_document_pictures(
    api, monkeypatch, fake_storage, text_only, error
):
    models = fake_models(monkeypatch, [question("Which database?"), question("Which cloud?")], doc_text=" ")
    sent = reader_fails_on_files(monkeypatch, models, error) if error else None
    sid = (await make_run(api))["run_id"]

    await send(api, sid, message="Build it", files=[docx_file()])
    await send(api, sid, answer="Postgres")

    assert (len(sent) if error else models["doc_reader"].calls) == 1  # the answer doesn't send the picture again
    assert "Requirements with a diagram" in inputs(models["pick_my_brain"])[-1]["original_request"]
    messages = (await load_run(sid)).messages
    assert messages[-1]["content"] == "Which cloud?"
    assert [m.get("unread_images") for m in messages] == [["brd.docx"], None, None, None]


@requires_db
async def test_refused_document_pictures_in_request_changes_mark_that_change(api, monkeypatch, fake_storage, text_only):
    models = fake_models(monkeypatch, [DONE, DONE])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build it")
    await wait_agents(sid)
    reader_fails_on_files(monkeypatch, models, litellm.BadRequestError("no images", **ERROR_FIELDS))

    await send(api, sid, feedback="Follow the attached document", files=[docx_file()])
    await wait_agents(sid)

    run = await load_run(sid)
    assert run.status == RunStatus.SPEC_READY
    assert [(m["kind"], m["unread_images"]) for m in run.messages if "unread_images" in m] == [("feedback", ["brd.docx"])]


@requires_db
@pytest.mark.parametrize(("final_list_no", "status", "error", "reason"), [
    (None, RunStatus.SPEC_READY, litellm.BadRequestError("no images", **ERROR_FIELDS), CHANGE_UNREADABLE),
    (1, RunStatus.TASKS_FINALIZED, litellm.BadRequestError("no images", **ERROR_FIELDS), CHANGE_UNREADABLE),
    (None, RunStatus.SPEC_READY, litellm.InternalServerError("no images", **ERROR_FIELDS), CHANGE_UNREADABLE),
    (None, RunStatus.SPEC_READY, litellm.NotFoundError("no images", **ERROR_FIELDS), CHANGE_UNREADABLE),
    (None, RunStatus.SPEC_READY, litellm.AuthenticationError("bad key", **ERROR_FIELDS), "rejected the API key"),
])
async def test_refused_picture_in_request_changes_keeps_the_run(
    api, monkeypatch, fake_storage, text_only, final_list_no, status, error, reason
):
    sid, models = await ready(api, monkeypatch, [DONE, DONE], [intent(doc_edit=True)])
    async with session_scope() as db:
        run = await db.get(Run, sid)
        run.final_list_no, run.status, run.tasks_finalized_at = final_list_no, status, utcnow()
        await db.commit()
    documents_written = models["hld"].calls
    with monkeypatch.context() as patch:
        reader_fails_on_files(patch, models, error)
        await send(api, sid, feedback="Add this form", files=[PHOTO])

    run = await load_run(sid)
    assert (run.status, run.error, run.failed_step, models["hld"].calls) == (status, None, None, documents_written)
    assert [m["kind"] for m in run.messages[-2:]] == ["feedback", "error"]
    entry = run.messages[-1]
    assert (entry["error_code"], entry["stage_no"]) == (FILES_UNREADABLE, 2)
    assert reason in entry["content"]
    assert ("photo.png" in entry["content"]) == (reason == CHANGE_UNREADABLE)

    # The next change works, and is not mixed up with the dropped one.
    await send(api, sid, feedback="Make the HLD shorter")
    await wait_agents(sid)
    run = await load_run(sid)
    assert (run.status, run.messages[-1]["kind"], models["hld"].calls) == (status, "output", documents_written + 1)
    context = inputs(models["hld"])[-1]["feedback_context"]
    assert "Make the HLD shorter" in context and "Add this form" not in context


@requires_db
@pytest.mark.parametrize(("operation", "new_entries"), [("write", []), ("read", ["feedback", "error"])])
async def test_storage_error_in_request_changes_keeps_the_run(api, monkeypatch, fake_storage, operation, new_entries):
    sid, _ = await ready(api, monkeypatch, [DONE, DONE], [intent(doc_edit=True)])
    entries_before = len((await load_run(sid)).messages)

    async def fail(*_):
        raise ConnectionError("storage is down")

    monkeypatch.setattr(fake_storage, operation, fail)
    await send(api, sid, feedback="Add this form", files=[PHOTO])

    run = await load_run(sid)
    assert (run.status, run.error, run.failed_step) == (RunStatus.SPEC_READY, None, None)
    assert [m["kind"] for m in run.messages[entries_before:]] == new_entries


@requires_db
@pytest.mark.parametrize("entry_fails", [False, True])
async def test_error_entry_is_saved_before_the_failed_status(api, monkeypatch, entry_fails):
    sid = (await make_run(api))["run_id"]
    status_at_entry = []
    append_message = runs.append_message

    async def append(run_id, entry):
        status_at_entry.append((await load_run(run_id)).status)
        if entry_fails:
            raise runs.MessageAppendConflict(run_id)
        return await append_message(run_id, entry)

    monkeypatch.setattr(runs, "append_message", append)
    if entry_fails:
        with pytest.raises(runs.MessageAppendConflict):
            await runs.set_failed(sid, FailedStep.QNA, "boom")
    else:
        await runs.set_failed(sid, FailedStep.QNA, "boom")

    assert status_at_entry == [RunStatus.CREATED]
    assert (await load_run(sid)).status == RunStatus.FAILED


@requires_db
async def test_unread_images_are_added_to_those_already_reported(api):
    sid = (await make_run(api))["run_id"]
    stage_no = (await load_run(sid)).current_stage_no
    await runs.append_message(sid, make_request_entry(stage_no, "Build it", unread_images=["brd.docx"]))

    await runs.set_unread_images(sid, ["brd.docx", "scope.xlsx"])

    assert (await load_run(sid)).messages[-1]["unread_images"] == ["brd.docx", "scope.xlsx"]


@requires_db
async def test_refused_picture_fails_the_run_without_blaming_the_document(api, monkeypatch, fake_storage, text_only):
    models = fake_models(monkeypatch, [question("Which database?")])
    sent = reader_fails_on_files(monkeypatch, models, litellm.BadRequestError("no images", **ERROR_FIELDS))
    sid = (await make_run(api))["run_id"]

    resp = await send(api, sid, message="Build it", files=[docx_file(), PHOTO])

    assert resp.json()["status"] == "failed"
    assert sent == [2, 1]  # both, then the photo alone
    entry = (await load_run(sid)).messages[-1]
    assert entry["error_code"] == FILES_UNREADABLE
    assert "photo.png" in entry["content"] and "brd.docx" not in entry["content"]


@requires_db
async def test_other_model_errors_still_fail_a_run_with_document_pictures(api, monkeypatch, fake_storage, text_only):
    models = fake_models(monkeypatch, [question("Which database?")])
    sent = reader_fails_on_files(monkeypatch, models, litellm.AuthenticationError("bad key", **ERROR_FIELDS))
    sid = (await make_run(api))["run_id"]

    resp = await send(api, sid, message="Build it", files=[docx_file()])

    assert (resp.json()["status"], sent) == ("failed", [1])
    messages = (await load_run(sid)).messages
    assert messages[-1]["error_code"] == "model_error" and "unread_images" not in messages[0]


async def test_images_of_a_run_started_before_the_standalone_mark_are_skipped(fake_storage, text_only):
    await fake_storage.write("image-1.png", b"png", "image/png")
    old = {"key": "image-1.png", "mime_type": "image/png"}
    assert (await orch._restore_file_parts([old]))[1] == []
    assert (await orch._restore_file_parts([{**old, "name": "brd.docx", "standalone": False}]))[1] == ["brd.docx"]


def test_only_errors_about_the_files_drop_the_pictures():
    for error in (litellm.BadRequestError, litellm.NotFoundError, litellm.InternalServerError, litellm.ContextWindowExceededError):
        assert may_be_caused_by_files(error("x", **ERROR_FIELDS))
    assert may_be_caused_by_files(litellm.APIError(413, "too large", **ERROR_FIELDS))
    for error in (litellm.AuthenticationError, litellm.RateLimitError, litellm.Timeout, litellm.APIConnectionError, litellm.ServiceUnavailableError):
        assert not may_be_caused_by_files(error("x", **ERROR_FIELDS))


def test_other_model_errors_do_not_blame_the_files():
    assert is_request_refused(litellm.BadRequestError("bad image", **ERROR_FIELDS))
    assert not is_request_refused(litellm.ContextWindowExceededError("too long", **ERROR_FIELDS))
    assert not is_request_refused(litellm.AuthenticationError("bad key", **ERROR_FIELDS))
    assert not is_request_refused(litellm.RateLimitError("slow down", **ERROR_FIELDS))
