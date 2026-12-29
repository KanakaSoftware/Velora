"""Tests for reading Excel uploads."""
import io
import zipfile

import pytest
from fastapi import UploadFile
from openpyxl import Workbook

from app.services import workflow_service as ws
from app.services.xlsx_text import extract_xlsx_images, extract_xlsx_text


def workbook_bytes(sheets: dict[str, list[list]]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets.items():
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
    buf = io.BytesIO()
    workbook.save(buf)
    return buf.getvalue()


def with_media(raw: bytes, images: dict[str, bytes]) -> bytes:
    """The workbook with files added where Excel keeps pasted images."""
    buf = io.BytesIO(raw)
    with zipfile.ZipFile(buf, "a") as archive:
        for name, data in images.items():
            archive.writestr(f"xl/media/{name}", data)
    return buf.getvalue()


def test_reads_every_sheet_and_keeps_columns_aligned():
    raw = workbook_bytes({
        "Features": [["ID", "Name", "Priority"], [1, None, "High"], [None, None, None], [2, "Two\nlines", None]],
        "Roles": [["Admin"]],
    })
    assert extract_xlsx_text(raw).splitlines() == [
        "[Sheet: Features]", "ID | Name | Priority", "1 |  | High", "2 | Two lines", "[Sheet: Roles]", "Admin",
    ]


async def test_upload_is_stored_and_its_text_extracted_without_a_notice(fake_storage):
    raw = workbook_bytes({"Features": [["Login", "Must have"]]})
    upload = UploadFile(io.BytesIO(raw), filename="Scope.XLSX")

    file_keys, notices, attachments = await ws.save_uploads([upload], "o@example.com", "p", "s")
    text = await ws.extract_text_from_files([upload])

    assert (file_keys, notices) == ([], [])
    assert fake_storage.files[attachments[0]["storage_key"]][0] == raw
    assert "Login | Must have" in text


def test_images_of_other_types_or_too_large_are_left_out():
    raw = with_media(workbook_bytes({"A": [["x"]]}), {
        "image1.PNG": b"png", "image2.emf": b"emf", "image3.png": b"x" * 11, "image4.jpeg": b"jpeg",
    })
    images = extract_xlsx_images(raw, {"image/png", "image/jpeg"}, max_bytes=10)
    assert images == [(b"png", "image/png"), (b"jpeg", "image/jpeg")]


async def test_images_are_stored_and_listed_for_the_doc_reader(fake_storage):
    raw = with_media(workbook_bytes({"Screens": [["Login"]]}), {"image1.png": b"png", "image2.jpg": b"jpg"})
    upload = UploadFile(io.BytesIO(raw), filename="scope.xlsx")

    file_keys, notices, attachments = await ws.save_uploads([upload], "o@example.com", "p", "s")

    folder = "o@example.com/p/s/uploads/scope.xlsx-images"
    assert file_keys == [
        {"text": "[Images from Excel workbook 'scope.xlsx']"},
        {"key": f"{folder}/image-1.png", "mime_type": "image/png"},
        {"key": f"{folder}/image-2.jpg", "mime_type": "image/jpeg"},
    ]
    assert fake_storage.files[f"{folder}/image-1.png"] == (b"png", "image/png")
    assert (notices, len(attachments)) == ([], 1)


async def test_unreadable_workbook_is_stored_without_images(fake_storage):
    upload = UploadFile(io.BytesIO(b"not a workbook"), filename="broken.xlsx")
    file_keys, _, attachments = await ws.save_uploads([upload], "o@example.com", "p", "s")
    assert file_keys == []
    assert attachments[0]["storage_key"] in fake_storage.files


@pytest.mark.parametrize("raw", [b"", b"not a workbook"])
async def test_unreadable_workbook_leaves_a_note_for_the_model(raw):
    text = await ws.extract_text_from_files([UploadFile(io.BytesIO(raw), filename="broken.xlsx")])
    assert "Could not extract text from 'broken.xlsx'" in text
