"""Text and image extraction from Word (.docx) documents."""

import io
from collections.abc import Collection, Iterator

import docx
from docx.document import Document
from docx.oxml.ns import qn

from app.services.embedded_images import EmbeddedImages

CELL_SEPARATOR = " | "
# What a run's elements other than text stand for.
RUN_SPACING = {qn("w:tab"): " ", qn("w:br"): "\n", qn("w:cr"): "\n"}


def _blocks(parent) -> Iterator:
    """The child elements, with content controls (fill-in fields) replaced by what they hold."""
    for element in parent:
        if element.tag != qn("w:sdt"):
            yield element
            continue
        content = element.find(qn("w:sdtContent"))
        if content is not None:
            yield from _blocks(content)


def _text(element) -> str:
    """The element's text, with its paragraphs and line breaks on separate lines."""
    parts: list[str] = []
    for node in element.iter(qn("w:p"), qn("w:t"), *RUN_SPACING):
        if node.tag == qn("w:p"):
            parts.append("\n")
        elif node.tag == qn("w:t"):
            parts.append(node.text or "")
        elif node.getparent().tag == qn("w:r"):  # w:tab is also a tab stop in the paragraph's settings
            parts.append(RUN_SPACING[node.tag])
    return "".join(parts).strip()


def _table_lines(table) -> Iterator[str]:
    for row in _blocks(table):
        if row.tag != qn("w:tr"):
            continue
        cells = [" ".join(_text(cell).split()) for cell in _blocks(row) if cell.tag == qn("w:tc")]
        if cells:
            yield CELL_SEPARATOR.join(cells)


def _body_lines(document: Document) -> Iterator[str]:
    """Paragraphs and table rows in reading order, with a blank line after each table."""
    for element in _blocks(document.element.body):
        if element.tag == qn("w:p"):
            if text := _text(element):
                yield text
        elif element.tag == qn("w:tbl"):
            if lines := list(_table_lines(element)):
                yield from lines
                yield ""


def _images(document: Document, mime_types: Collection[str], max_bytes: int) -> EmbeddedImages:
    parts = [
        rel.target_part for rel in document.part.rels.values()
        if not rel.is_external and "image" in rel.reltype.lower() and rel.target_part.content_type in mime_types
    ]
    readable = tuple((part.blob, part.content_type) for part in parts if len(part.blob) <= max_bytes)
    return EmbeddedImages(readable, has_oversized=len(readable) < len(parts))


def read_docx(raw: bytes, mime_types: Collection[str], max_bytes: int) -> tuple[str, EmbeddedImages]:
    """The document's text, and its images of one of `mime_types`."""
    document = docx.Document(io.BytesIO(raw))
    return "\n".join(_body_lines(document)), _images(document, mime_types, max_bytes)
