"""Database access for the run_documents table (document versions)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run, RunDocument
from app.repositories import projects

# session_key of the saved task lists (tasks.json); not an agent document.
TASKS_KEY = "tasks"


async def next_version(db: AsyncSession, session_id: str, session_key: str) -> int:
    current = await db.scalar(
        select(func.max(RunDocument.version)).where(
            RunDocument.session_id == session_id,
            RunDocument.session_key == session_key,
        )
    )
    return (current or 0) + 1


async def add(
    db: AsyncSession, session_id: str, session_key: str, version: int, storage_key: str, stage_no: int
) -> RunDocument:
    doc = RunDocument(
        session_id=session_id, session_key=session_key, version=version,
        storage_key=storage_key, stage_no=stage_no,
    )
    db.add(doc)
    project_id = await db.scalar(select(Run.project_id).where(Run.session_id == session_id))
    await projects.touch(db, project_id)
    await db.commit()
    return doc


async def list_versions(db: AsyncSession, session_id: str) -> list[RunDocument]:
    """Every version of every agent document of the run, oldest first."""
    return list(await db.scalars(
        select(RunDocument)
        .where(RunDocument.session_id == session_id, RunDocument.session_key != TASKS_KEY)
        .order_by(RunDocument.created_at, RunDocument.version)
    ))


async def get_version(db: AsyncSession, session_id: str, session_key: str, version: int | None) -> RunDocument | None:
    """One version of a document; the latest when version is None."""
    query = select(RunDocument).where(
        RunDocument.session_id == session_id, RunDocument.session_key == session_key
    )
    if version is None:
        query = query.order_by(RunDocument.version.desc()).limit(1)
    else:
        query = query.where(RunDocument.version == version)
    return await db.scalar(query)


async def finalized_lists(db: AsyncSession, session_id: str) -> list[RunDocument]:
    """The tasks.json row of every finalized task list of the run, newest list first."""
    return list(await db.scalars(
        select(RunDocument)
        .where(RunDocument.session_id == session_id, RunDocument.session_key == TASKS_KEY)
        .order_by(RunDocument.version.desc())
    ))


async def latest_in_stage(db: AsyncSession, session_id: str, stage_no: int) -> list[RunDocument]:
    """Latest version of each document written in the given stage, in order of first write."""
    docs = await db.scalars(
        select(RunDocument)
        .where(RunDocument.session_id == session_id, RunDocument.stage_no == stage_no)
        .order_by(RunDocument.created_at, RunDocument.version)
    )
    latest: dict[str, RunDocument] = {}
    for doc in docs:
        latest[doc.session_key] = doc  # a dict keeps the position of the first write
    return list(latest.values())


async def max_version_by_run(db: AsyncSession, run_ids: list[str]) -> dict[str, int]:
    """Highest agent document version per run (runs without documents are absent)."""
    if not run_ids:
        return {}
    rows = await db.execute(
        select(RunDocument.session_id, func.max(RunDocument.version))
        .where(RunDocument.session_id.in_(run_ids), RunDocument.session_key != TASKS_KEY)
        .group_by(RunDocument.session_id)
    )
    return {session_id: version for session_id, version in rows}


async def latest_versions_by_run(db: AsyncSession, run_ids: list[str]) -> dict[str, dict[str, int]]:
    """Latest version of each agent document per run: {run_id: {session_key: version}}."""
    if not run_ids:
        return {}
    rows = await db.execute(
        select(RunDocument.session_id, RunDocument.session_key, func.max(RunDocument.version))
        .where(RunDocument.session_id.in_(run_ids), RunDocument.session_key != TASKS_KEY)
        .group_by(RunDocument.session_id, RunDocument.session_key)
    )
    result: dict[str, dict[str, int]] = {}
    for session_id, session_key, version in rows:
        result.setdefault(session_id, {})[session_key] = version
    return result
