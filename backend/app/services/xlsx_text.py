"""Text and image extraction from Excel (.xlsx) workbooks."""

import io
import zipfile
from collections.abc import Collection, Iterator
from pathlib import PurePosixPath

from openpyxl import load_workbook

from app.services.embedded_images import EmbeddedImages

CELL_SEPARATOR = " | "
# Where a workbook, itself a zip file, keeps its pasted images.
IMAGES_FOLDER = "xl/media/"
# The pictures every provider reads. Fixed here because mimetypes.guess_type depends on the machine.
IMAGE_MIME_BY_SUFFIX = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp",
}


def _cell_text(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _sheet_lines(sheet) -> Iterator[str]:
    """The sheet's non-empty rows. Inner blank cells are kept so columns line up."""
    # Some exporters record a wrong sheet size, which read-only mode would trust.
    sheet.reset_dimensions()
    for row in sheet.iter_rows(values_only=True):
        cells = [_cell_text(value) for value in row]
        while cells and not cells[-1]:
            cells.pop()
        if cells:
            yield CELL_SEPARATOR.join(cells)


def _workbook_lines(workbook) -> Iterator[str]:
    """A heading and the rows of each sheet that has any, so a workbook without cell text gives none."""
    for sheet in workbook.worksheets:
        if lines := list(_sheet_lines(sheet)):
            yield f"[Sheet: {sheet.title}]"
            yield from lines


def extract_xlsx_text(raw: bytes) -> str:
    """Every sheet's rows as text. Formulas give their last saved value."""
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        return "\n".join(_workbook_lines(workbook))
    finally:
        workbook.close()


def extract_xlsx_images(raw: bytes, mime_types: Collection[str], max_bytes: int) -> EmbeddedImages:
    """The pasted images of one of `mime_types`. Charts aren't images."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        named = [
            (entry, IMAGE_MIME_BY_SUFFIX.get(PurePosixPath(entry.filename).suffix.lower()))
            for entry in archive.infolist()
            if entry.filename.startswith(IMAGES_FOLDER)
        ]
        images = [(entry, mime) for entry, mime in named if mime in mime_types]
        readable = tuple((archive.read(entry), mime) for entry, mime in images if entry.file_size <= max_bytes)
        return EmbeddedImages(readable, has_oversized=len(readable) < len(images))
