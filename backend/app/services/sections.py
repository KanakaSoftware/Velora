"""Split run documents into sections (Markdown headings) with stable IDs, and flag stale cards."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run
from app.orchestrator.planner import AGENT_OUTPUT_MAP
from app.repositories import run_documents
from app.services.storage import get_storage

_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_REQUIREMENT_ID = re.compile(r"\b(?:FR|NFR|BR|US|EP)-\d{2,4}\b")
_MAX_SLUG = 60

# Cards are built from project_management (pm.md), so it is never linked as a section.
PM_DOC = "project_management"

_DOC_BY_SESSION_KEY = {session_key: doc for doc, (_, session_key) in AGENT_OUTPUT_MAP.items()}

# Parsed documents by storage_key; stored files never change.
_cache: dict[str, list["Section"]] = {}


@dataclass(frozen=True)
class Section:
    id: str            # "lld#payments-api" or "specification#FR-001"
    doc: str           # registry name
    version: int
    heading: str       # heading text without '#'
    level: int         # 1–4
    content_hash: str  # sha256 of the whitespace-normalised body, heading line included


def _slug(text: str) -> str:
    """Lower-case, non-alphanumerics to '-', collapsed, trimmed, at most 60 chars."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:_MAX_SLUG].strip("-")


def _hash(lines: list[str]) -> str:
    normalised = " ".join(" ".join(lines).split())
    return hashlib.sha256(normalised.encode()).hexdigest()


def split_sections(doc: str, version: int, markdown: str) -> list[Section]:
    """Every '#'–'####' heading outside fenced code blocks, as a Section whose body runs
    to the next heading of the same or a higher level."""
    lines = markdown.splitlines()
    headings: list[tuple[int, int, str]] = []  # (line index, level, text)
    in_fence = False
    for i, line in enumerate(lines):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence and (m := _HEADING.match(line)):
            headings.append((i, len(m.group(1)), m.group(2)))

    sections: list[Section] = []
    seen: dict[str, int] = {}
    for n, (start, level, text) in enumerate(headings):
        end = next((i for i, lvl, _ in headings[n + 1:] if lvl <= level), len(lines))
        match = _REQUIREMENT_ID.search(text)
        key = match.group(0) if match else _slug(text)
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key = f"{key}-{seen[key]}"
        sections.append(Section(
            id=f"{doc}#{key}", doc=doc, version=version, heading=text, level=level,
            content_hash=_hash(lines[start:end]),
        ))
    return sections


async def list_sections(db: AsyncSession, run: Run, versions: dict[str, int]) -> list[Section]:
    """Sections of each document at the given version, loaded from storage."""
    storage = await get_storage(db)
    sections: list[Section] = []
    for doc, version in versions.items():
        row = await run_documents.get_version(db, run.session_id, AGENT_OUTPUT_MAP[doc][1], version)
        if row is None:
            continue
        if row.storage_key not in _cache:
            if storage is None:
                raise RuntimeError("Document storage is not configured.")
            markdown = (await storage.read(row.storage_key)).decode("utf-8", errors="replace")
            _cache[row.storage_key] = split_sections(doc, version, markdown)
        sections.extend(_cache[row.storage_key])
    return sections


def doc_versions(versions_by_key: dict[str, int]) -> dict[str, int]:
    """{session_key: version} → {doc: version}, agent documents only."""
    return {_DOC_BY_SESSION_KEY[k]: v for k, v in versions_by_key.items() if k in _DOC_BY_SESSION_KEY}


async def latest_doc_versions(db: AsyncSession, run_id: str) -> dict[str, int]:
    """Latest version of each agent document of the run: {doc: version}."""
    return doc_versions((await run_documents.latest_versions_by_run(db, [run_id])).get(run_id, {}))


def without_pm(versions: dict[str, int]) -> dict[str, int]:
    """The versions minus project_management."""
    return {doc: v for doc, v in versions.items() if doc != PM_DOC}


def specs_changed(source: dict[str, int] | None, latest: dict[str, int]) -> bool:
    """A document the list was built from has a newer version."""
    return any(latest.get(doc, 0) > v for doc, v in (source or {}).items())


async def stale_checker(
    db: AsyncSession, run: Run, source: dict[str, int], latest: dict[str, int]
) -> Callable[[list[str]], bool]:
    """is_stale(spec_refs): a ref is missing from the latest sections or its content changed.
    Loads no documents when nothing changed."""
    if not specs_changed(source, latest):
        return lambda refs: False
    old = {s.id: s.content_hash for s in await list_sections(db, run, without_pm(source))}
    new = {s.id: s.content_hash for s in await list_sections(db, run, without_pm(latest))}
    return lambda refs: any(r not in new or new[r] != old.get(r) for r in refs)
