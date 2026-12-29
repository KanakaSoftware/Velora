"""Text and image extraction from Excel (.xlsx) workbooks."""

import io
import zipfile
from collections.abc import Collection, Iterator
from pathlib import PurePosixPath

from openpyxl import load_workbook

CELL_SEPARATOR = " | "
# Where a workbook, itself a zip file, keeps its pasted images.
IMAGES_FOLDER = "xl/media/"
# Fixed here because mimetypes.guess_type depends on the machine (no .webp on Python 3.12).
IMAGE_MIME_BY_SUFFIX = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
}


def _cell_text(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _workbook_lines(workbook) -> Iterator[str]:
    """A heading per sheet, then its non-empty rows. Inner blank cells are kept so columns line up."""
    for sheet in workbook.worksheets:
        yield f"[Sheet: {sheet.title}]"
        # Some exporters record a wrong sheet size, which read-only mode would trust.
        sheet.reset_dimensions()
        for row in sheet.iter_rows(values_only=True):
            cells = [_cell_text(value) for value in row]
            while cells and not cells[-1]:
                cells.pop()
            if cells:
                yield CELL_SEPARATOR.join(cells)


def extract_xlsx_text(raw: bytes) -> str:
    """Every sheet's rows as text. Formulas give their last saved value."""
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        return "\n".join(_workbook_lines(workbook))
    finally:
        workbook.close()


def extract_xlsx_images(raw: bytes, mime_types: Collection[str], max_bytes: int) -> list[tuple[bytes, str]]:
    """(bytes, mime_type) of each pasted image of one of `mime_types` and at most `max_bytes`. Charts aren't images."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        candidates = [
            (entry, IMAGE_MIME_BY_SUFFIX.get(PurePosixPath(entry.filename).suffix.lower()))
            for entry in archive.infolist()
            if entry.filename.startswith(IMAGES_FOLDER) and entry.file_size <= max_bytes
        ]
        return [(archive.read(entry), mime) for entry, mime in candidates if mime in mime_types]
