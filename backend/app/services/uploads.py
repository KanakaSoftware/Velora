"""Uploaded files of the first request and of Request Changes: checked and read, then stored."""

import asyncio
import codecs
import io
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from pypdf import PdfReader

from app.core.constants import MAX_UPLOAD_BYTES
from app.core.llm import known_without_images, supports_pdf
from app.core.logging_config import get_logger
from app.services.docx_text import read_docx
from app.services.embedded_images import EmbeddedImages
from app.services.storage import build_storage_key, get_storage
from app.services.xlsx_text import IMAGE_MIME_BY_SUFFIX, extract_xlsx_images, extract_xlsx_text

logger = get_logger(__name__)

UPLOADS_FOLDER = "uploads"

DOCX_SUFFIX = ".docx"
XLSX_SUFFIX = ".xlsx"
PDF_MIME = "application/pdf"
TEXT_SUFFIXES = (
    ".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".xml", ".toml", ".ini", ".sql", ".sh",
    ".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".py",
)
# Every accepted type; the frontend's list is ACCEPTED_FILE_EXTENSIONS. Fixed here because
# mimetypes.guess_type depends on the machine.
MIME_BY_SUFFIX = {
    DOCX_SUFFIX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    XLSX_SUFFIX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pdf": PDF_MIME,
    **IMAGE_MIME_BY_SUFFIX,
    **dict.fromkeys(TEXT_SUFFIXES, "text/plain"),
}
IMAGE_MIMES = frozenset(IMAGE_MIME_BY_SUFFIX.values())
MAX_EMBEDDED_IMAGE_BYTES = 4 * 1024 * 1024  # per image inside a .docx or .xlsx
EMBEDDED_IMAGES_LABELS = {
    DOCX_SUFFIX: "[Images from Word document '{name}']",
    XLSX_SUFFIX: "[Images from Excel workbook '{name}']",
}

# How old Office files start, and password-protected .docx and .xlsx files too.
OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
UTF16_BOMS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
FALLBACK_ENCODING = "cp1252"  # what Windows programs write when they don't use Unicode

BYTES_PER_MB = 1024 * 1024
LIMIT_MB = MAX_UPLOAD_BYTES // BYTES_PER_MB
UNUSABLE_DETAIL = "These files can't be used: {problems}."
TOTAL_TOO_LARGE_DETAIL = "The files are too large together ({size_mb:.1f} MB). The limit is {limit_mb} MB for one message."

TOO_LARGE = f"larger than {LIMIT_MB} MB"
OLD_WORD = "old Word format, save it as .docx"
OLD_EXCEL = "old Excel format, save it as .xlsx"
SAVE_AS_BY_SUFFIX = {".doc": OLD_WORD, ".xls": OLD_EXCEL}
UNSUPPORTED = "this file type isn't supported"
EMPTY = "it's empty"
DAMAGED = "it's damaged"
PASSWORD_PROTECTED = "password-protected"
PROTECTED_OR_OLD = "password-protected or in an old Office format"
NOT_TEXT = "it isn't a text file"
MODEL_WITHOUT_IMAGES = "the AI model doesn't support pictures; choose one that does in Settings"
NOTHING_READABLE = "it has no text or pictures that can be read"
ONLY_PICTURES = "it only has pictures, which the AI model doesn't support; choose one that does in Settings"
SCANNED_PDF = (
    "it has no readable text, and the AI model may not support PDFs; "
    "choose one that does in Settings, or upload its pages as pictures"
)


class UnusableFile(ValueError):
    """Why one file can't be used, as shown to the user."""


class ChangeFilesUnread(Exception):
    """Reading the files of a change failed, for the reason in __cause__. No document was touched yet."""


class UploadsUnreadable(Exception):
    """The model failed on the uploaded files, or returned nothing for them. Its text is for the first
    request, which fails the run; `change_message` is for Request Changes, which doesn't."""

    def __init__(self, names: Iterable[str]):
        cause = (
            f"The AI model couldn't process these files: {', '.join(dict.fromkeys(names))}. "
            "It may not support them, it may be temporarily unavailable, or there may be a problem with your "
            "AI provider account, such as low balance. Check these, or "
        )
        super().__init__(f"{cause}start a new run without them.")
        self.change_message = f"{cause}send the change without them."


@dataclass(frozen=True)
class ReadFile:
    """An upload that passed the checks."""
    name: str
    raw: bytes
    text: str | None = None  # None for a PDF or picture, which the model step reads
    images: EmbeddedImages = EmbeddedImages()

    @property
    def suffix(self) -> str:
        return Path(self.name).suffix.lower()

    @property
    def mime_type(self) -> str:
        return MIME_BY_SUFFIX[self.suffix]


@dataclass
class StoredUploads:
    """What a run needs from its stored files."""
    text: str = ""
    # For the model step, in upload order: {"key", "mime_type", "name", "standalone"} of each PDF and
    # picture; a document's pictures follow a {"text": label, "standalone"} entry.
    file_keys: list[dict] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)  # {name, storage_key}, for the chat entry
    unread_images: list[str] = field(default_factory=list)  # documents with pictures that won't be read


# ── Reading ───────────────────────────────────────────────────────────────────

def decode_text(raw: bytes) -> str:
    """UTF-8, UTF-16 when marked as such, else Windows-1252."""
    if raw.startswith(UTF16_BOMS):
        return raw.decode("utf-16", errors="replace")
    if b"\0" in raw:
        raise UnusableFile(NOT_TEXT)
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode(FALLBACK_ENCODING, errors="replace")


def pdf_text(raw: bytes) -> str:
    """Text of a PDF, extracted in code for a model that can't read PDFs."""
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(raw)).pages).strip()


def _check_pdf(raw: bytes) -> None:
    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted and not reader.decrypt(""):
        raise UnusableFile(PASSWORD_PROTECTED)
    if not reader.pages:
        raise UnusableFile(EMPTY)
    if not supports_pdf() and not pdf_text(raw):
        raise UnusableFile(SCANNED_PDF)


def _read_office(name: str, suffix: str, raw: bytes) -> ReadFile:
    if raw.startswith(OLE_SIGNATURE):
        raise UnusableFile(PROTECTED_OR_OLD)
    if suffix == DOCX_SUFFIX:
        text, images = read_docx(raw, IMAGE_MIMES, MAX_EMBEDDED_IMAGE_BYTES)
    else:
        text, images = extract_xlsx_text(raw), extract_xlsx_images(raw, IMAGE_MIMES, MAX_EMBEDDED_IMAGE_BYTES)
    if not text.strip() and not images.readable:
        raise UnusableFile(NOTHING_READABLE)
    if not text.strip() and known_without_images():
        raise UnusableFile(ONLY_PICTURES)
    return ReadFile(name, raw, text, images)


def _read_supported(name: str, suffix: str, raw: bytes) -> ReadFile:
    """Read a file of an accepted type; raises UnusableFile, or the reader's own error when it is damaged."""
    if not raw:
        raise UnusableFile(EMPTY)
    if suffix in (DOCX_SUFFIX, XLSX_SUFFIX):
        return _read_office(name, suffix, raw)
    if suffix in TEXT_SUFFIXES:
        text = decode_text(raw)
        if not text.strip():
            raise UnusableFile(EMPTY)
        return ReadFile(name, raw, text)
    if MIME_BY_SUFFIX[suffix] == PDF_MIME:
        _check_pdf(raw)
    elif known_without_images():
        raise UnusableFile(MODEL_WITHOUT_IMAGES)
    return ReadFile(name, raw)


def _read_file(name: str, raw: bytes) -> ReadFile:
    suffix = Path(name).suffix.lower()
    if suffix not in MIME_BY_SUFFIX:
        raise UnusableFile(SAVE_AS_BY_SUFFIX.get(suffix, UNSUPPORTED))
    if len(raw) > MAX_UPLOAD_BYTES:
        raise UnusableFile(TOO_LARGE)
    try:
        return _read_supported(name, suffix, raw)
    except UnusableFile:
        raise
    except Exception as exc:  # the readers raise many types for a damaged file
        logger.warning("file.unreadable", filename=name, error=str(exc), error_type=type(exc).__name__)
        raise UnusableFile(DAMAGED) from exc


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


async def read_uploads(files: list[UploadFile]) -> list[ReadFile]:
    """Check and read every file, saving nothing. One HTTP 400 names each file that can't be used and why."""
    read_files: list[ReadFile] = []
    problems: list[str] = []
    for upload in files:
        name = upload.filename or "unnamed"
        try:
            # One byte over the limit is enough to know that a file is too large.
            raw = await upload.read(MAX_UPLOAD_BYTES + 1)
            read_files.append(await asyncio.to_thread(_read_file, name, raw))
        except UnusableFile as exc:
            problems.append(f"{name} ({exc})")
    if problems:
        logger.warning("file.uploads_refused", problems=problems)
        raise _bad_request(UNUSABLE_DETAIL.format(problems=", ".join(problems)))
    total = sum(len(file.raw) for file in read_files)
    if total > MAX_UPLOAD_BYTES:
        raise _bad_request(TOTAL_TOO_LARGE_DETAIL.format(size_mb=total / BYTES_PER_MB, limit_mb=LIMIT_MB))
    return read_files


# ── Storing ───────────────────────────────────────────────────────────────────

def _safe_filename(filename: str, taken: set[str]) -> str:
    """Strip path separators and make the name unique within the upload batch
    (brd.docx, brd-2.docx, brd-3.docx…)."""
    name = filename.replace("\\", "/").split("/")[-1].strip()
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, n = name, 1
    while candidate in taken:
        n += 1
        candidate = f"{stem}-{n}{suffix}"
    taken.add(candidate)
    return candidate


def is_optional(entry: dict) -> bool:
    """A picture (or its label) from a document whose text was read: the run can go on without it.
    Entries stored before this mark existed don't have it."""
    return entry.get("standalone") is False


async def store_uploads(
    read_files: list[ReadFile], user_email: str, project_id: str, run_id: str, folder: str = UPLOADS_FOLDER
) -> StoredUploads:
    """Save the files under the run's `folder`; returns their text and what the model step has to read."""
    stored = StoredUploads()
    if not read_files:
        return stored
    storage = await get_storage()
    if storage is None:
        raise RuntimeError("Document storage is not configured.")
    skip_images = known_without_images()
    taken: set[str] = set()
    texts: list[str] = []

    async def _store(name: str, data: bytes, mime_type: str) -> str:
        key = build_storage_key(user_email, project_id, run_id, folder, name)
        await storage.write(key, data, mime_type)
        return key

    for file in read_files:
        safe_name = _safe_filename(file.name, taken)
        key = await _store(safe_name, file.raw, file.mime_type)
        stored.attachments.append({"name": file.name, "storage_key": key})
        if file.text is None:
            stored.file_keys.append({"key": key, "mime_type": file.mime_type, "name": file.name, "standalone": True})
            continue
        only_images = not file.text.strip()
        if not only_images:
            texts.append(f"=== {file.name} ===\n{file.text}\n=== end {file.name} ===")
        ignore_images = skip_images and not only_images
        if file.images.has_oversized or (ignore_images and file.images.readable):
            stored.unread_images.append(file.name)
        if ignore_images or not file.images.readable:
            continue
        label = EMBEDDED_IMAGES_LABELS[file.suffix].format(name=file.name)
        stored.file_keys.append({"text": label, "standalone": only_images})
        for n, (data, mime_type) in enumerate(file.images.readable, start=1):
            # The full name keeps brd.xlsx's images apart from brd.docx's.
            image_name = f"{safe_name}-images/image-{n}.{mime_type.split('/')[-1].replace('jpeg', 'jpg')}"
            image_key = await _store(image_name, data, mime_type)
            stored.file_keys.append(
                {"key": image_key, "mime_type": mime_type, "name": file.name, "standalone": only_images}
            )

    stored.text = "\n\n".join(texts)
    logger.info(
        "file.uploads_saved",
        run_id=run_id,
        file_count=len(read_files),
        text_chars=len(stored.text),
        model_readable=sum(1 for entry in stored.file_keys if "key" in entry),
        unread_images=stored.unread_images,
    )
    return stored
