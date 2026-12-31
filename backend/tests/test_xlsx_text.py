"""Tests for reading Excel uploads."""
import io
import zipfile

from openpyxl import Workbook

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


def test_images_of_other_types_or_too_large_are_left_out():
    raw = with_media(workbook_bytes({"A": [["x"]]}), {
        "image1.PNG": b"png", "image2.emf": b"emf", "image3.png": b"x" * 11, "image4.jpeg": b"jpeg",
    })
    images = extract_xlsx_images(raw, {"image/png", "image/jpeg"}, max_bytes=10)
    assert images.readable == ((b"png", "image/png"), (b"jpeg", "image/jpeg"))
    assert images.has_oversized
    assert not extract_xlsx_images(raw, {"image/png", "image/jpeg"}, max_bytes=11).has_oversized
