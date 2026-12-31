"""Database access for the runs table."""

import uuid
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import get_logger
from app.db.base import utcnow
from app.db.models import FailedStep, Project, Run, RunStatus
from app.db.session import session_scope
from app.repositories import projects
from app.schemas.messages import FILES_UNREADABLE, make_error_entry

logger = get_logger(__name__)

RESTART_INTERRUPTED_ERROR = "Interrupted by a server restart"


class MessageAppendConflict(Exception):
    """A chat write lost the optimistic-lock race on every retry."""


async def create_in_project(db: AsyncSession, project_id: str, user_email: str) -> Run:
    """New empty run in `created`. run_number = max over all the project's runs (deleted
    included) + 1; retried once if a concurrent create took the same number."""
    for attempt in range(2):
        current = await db.scalar(select(func.max(Run.run_number)).where(Run.project_id == project_id))
        run = Run(
            session_id=str(uuid.uuid4()),
            project_id=project_id,
            user_email=user_email,
            run_number=(current or 0) + 1,
            status=RunStatus.CREATED,
        )
        db.add(run)
        try:
            await db.commit()
            return run
        except IntegrityError:
            await db.rollback()
            if attempt == 1:
                raise
            logger.warning("runs.create.run_number_conflict", project_id=project_id)


async def get(db: AsyncSession, session_id: str) -> Run | None:
    return await db.get(Run, session_id)


async def get_for_user(db: AsyncSession, session_id: str, user_email: str) -> Run | None:
    """The run, or None if it doesn't exist, belongs to someone else, or it or its project is deleted."""
    return await db.scalar(
        select(Run)
        .join(Project, Project.id == Run.project_id)
        .where(
            Run.session_id == session_id,
            Run.user_email == user_email,
            Run.deleted_at.is_(None),
            Project.deleted_at.is_(None),
        )
    )


async def list_for_project(db: AsyncSession, project_id: str) -> list[Run]:
    """Non-deleted runs, newest run_number first."""
    return list(await db.scalars(
        select(Run)
        .where(Run.project_id == project_id, Run.deleted_at.is_(None))
        .order_by(Run.run_number.desc())
    ))


async def soft_delete(db: AsyncSession, run: Run) -> None:
    run.deleted_at = utcnow()
    await projects.touch(db, run.project_id)
    await db.commit()


async def set_status(db: AsyncSession, session_id: str, status: RunStatus, error: str | None = None) -> None:
    await db.execute(
        update(Run).where(Run.session_id == session_id).values(status=status, error=error)
    )
    await _touch_project_of(db, session_id)
    await db.commit()


async def set_setup(
    db: AsyncSession, session_id: str, start_date: date, target_end_date: date, note: str | None,
    hours_per_point: float | None,
) -> None:
    """The dates, note and point value sent with the first message (no point value keeps the default)."""
    values = {"start_date": start_date, "target_end_date": target_end_date, "note": note}
    if hours_per_point is not None:
        values["hours_per_point"] = hours_per_point
    await db.execute(update(Run).where(Run.session_id == session_id).values(**values))
    await db.commit()


async def update_setup(db: AsyncSession, run: Run, fields: dict) -> None:
    """Set the run's setup fields (PATCH /runs/{id}), touch the project and commit."""
    for name, value in fields.items():
        setattr(run, name, value)
    await projects.touch(db, run.project_id)
    await db.commit()


async def set_requirements(db: AsyncSession, session_id: str, requirements: str) -> None:
    await db.execute(update(Run).where(Run.session_id == session_id).values(requirements=requirements))
    await db.commit()


async def next_stage(db: AsyncSession, session_id: str) -> int:
    """current_stage_no += 1 (0 → 1 on the first message); returns the new stage."""
    await db.execute(
        update(Run)
        .where(Run.session_id == session_id)
        .values(current_stage_no=Run.current_stage_no + 1)
    )
    stage = await db.scalar(select(Run.current_stage_no).where(Run.session_id == session_id))
    await db.commit()
    return stage


async def append_message(
    run_id: str, entry: dict, nth_in_stage: int | None = None, retries: int = 3
) -> dict:
    """Append a chat entry with the next seq, safe against concurrent appends.

    With nth_in_stage=n the write is skipped when the entry's stage already has more
    than n entries of the same kind, and that existing entry is returned. The grill loop
    uses this because ADK re-runs the orchestrator from the top on every resume.
    """
    for attempt in range(retries + 1):
        async with session_scope() as db:
            row = await db.get(Run, run_id)
            if nth_in_stage is not None:
                same = [m for m in row.messages if m["stage_no"] == entry["stage_no"] and m["kind"] == entry["kind"]]
                if len(same) > nth_in_stage:
                    return same[nth_in_stage]
            entry = {**entry, "seq": len(row.messages) + 1}
            if await _save_messages(db, row, [*row.messages, entry]):
                return entry
        logger.warning("runs.append_message.conflict", run_id=run_id, attempt=attempt)
    raise MessageAppendConflict(run_id)


async def set_unread_images(run_id: str, names: list[str], retries: int = 3) -> None:
    """Add `names` to unread_images on the current stage's request or feedback entry."""
    for attempt in range(retries + 1):
        async with session_scope() as db:
            row = await db.get(Run, run_id)
            messages = [
                {**m, "unread_images": list(dict.fromkeys([*m.get("unread_images", []), *names]))}
                if m["stage_no"] == row.current_stage_no and m["kind"] in ("request", "feedback") else m
                for m in row.messages
            ]
            if await _save_messages(db, row, messages):
                return
        logger.warning("runs.set_unread_images.conflict", run_id=run_id, attempt=attempt)
    raise MessageAppendConflict(run_id)


async def _save_messages(db: AsyncSession, row: Run, messages: list[dict]) -> bool:
    """Replace the run's chat entries; False when they changed since `row` was read."""
    result = await db.execute(
        update(Run)
        .where(Run.session_id == row.session_id, Run.messages_version == row.messages_version)
        .values(messages=messages, messages_version=row.messages_version + 1, updated_at=utcnow())
    )
    if result.rowcount != 1:
        return False
    await projects.touch(db, row.project_id)
    return True


async def set_failed(run_id: str, step: FailedStep, message: str, error_code: str | None = None) -> None:
    """status=failed with failed_step and error, plus one error chat entry: error_code's text,
    or `message` when it names the files the model couldn't read. The entry comes first, because
    a client that sees the status loads the messages once."""
    async with session_scope() as db:
        stage_no = await db.scalar(select(Run.current_stage_no).where(Run.session_id == run_id))
    content = message if error_code == FILES_UNREADABLE else None
    try:
        await append_message(run_id, make_error_entry(stage_no, error_code or f"{step}_failed", content))
    finally:
        async with session_scope() as db:
            await db.execute(
                update(Run)
                .where(Run.session_id == run_id)
                .values(status=RunStatus.FAILED, failed_step=step, error=message)
            )
            await _touch_project_of(db, run_id)


async def mark_interrupted(db: AsyncSession, user_email: str | None = None) -> int:
    """Restart recovery: fail runs whose work died with the previous process (only `user_email`'s when given)."""
    query = select(Run).where(Run.status.in_([RunStatus.GENERATING_SPEC, RunStatus.QNA_RUNNING]))
    if user_email is not None:
        query = query.where(Run.user_email == user_email)
    interrupted = list(await db.scalars(query))
    for run in interrupted:
        step = FailedStep.SPEC if run.status == RunStatus.GENERATING_SPEC else FailedStep.QNA
        await set_failed(run.session_id, step, RESTART_INTERRUPTED_ERROR, error_code="interrupted")
    return len(interrupted)


async def _touch_project_of(db: AsyncSession, run_id: str) -> None:
    project_id = await db.scalar(select(Run.project_id).where(Run.session_id == run_id))
    await projects.touch(db, project_id)
