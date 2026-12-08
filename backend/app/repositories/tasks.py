"""Database access for the tasks table (task cards)."""

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Run, RunDocument, Task
from app.repositories.run_documents import TASKS_KEY

BOARD_TYPES = ("story", "task", "subtask")
# Children before parents: a card's parent is always one level up (subtask → task → story → epic).
DELETE_ORDER = ("subtask", "task", "story", "epic")


@dataclass(frozen=True)
class TaskCounts:
    draft: int = 0       # cards in the draft list
    done: int = 0        # board cards of the final list in `done`
    total: int = 0       # board cards of the final list


def insert_list(db: AsyncSession, cards: list[Task]) -> None:
    """Add the cards of a new list; parents must come before their children. Committed by the caller."""
    db.add_all(cards)


async def get_list(db: AsyncSession, run_id: str, list_no: int) -> list[Task]:
    """Every card of one list, in no particular order, refreshed from the database."""
    return list(await db.scalars(
        select(Task).where(Task.run_id == run_id, Task.list_no == list_no).execution_options(populate_existing=True)
    ))


async def get(db: AsyncSession, task_id: str) -> Task | None:
    """The card, refreshed from the database (None if it was deleted)."""
    return await db.get(Task, task_id, populate_existing=True)


def update(task: Task, fields: dict) -> None:
    """Set the given fields on a draft card and mark it edited. Committed by the caller."""
    for name, value in fields.items():
        setattr(task, name, value)
    task.is_edited = True


async def delete_with_children(db: AsyncSession, cards: list[Task]) -> None:
    """Delete the first card with its descendants (the rest of `cards`)."""
    if db.get_bind().dialect.name == "mssql":  # no ON DELETE CASCADE there
        await _delete_by_level(db, cards)
    else:
        await db.execute(delete(Task).where(Task.id == cards[0].id))


async def _delete_by_level(db: AsyncSession, cards: list[Task]) -> None:
    """Delete the cards one level at a time, children before parents."""
    for item_type in DELETE_ORDER:
        ids = [c.id for c in cards if c.item_type == item_type]
        if ids:
            await db.execute(delete(Task).where(Task.id.in_(ids)))


def remove_from_depends_on(cards: list[Task], ids: set[str]) -> list[Task]:
    """Drop the ids from every card's depends_on; returns the cards that changed."""
    unlinked = []
    for card in cards:
        kept = [d for d in card.depends_on if d not in ids]
        if len(kept) != len(card.depends_on):
            card.depends_on = kept
            unlinked.append(card)
    return unlinked


async def delete_list(db: AsyncSession, run_id: str, list_no: int) -> None:
    await db.execute(delete(Task).where(Task.run_id == run_id, Task.list_no == list_no))


async def delete_other_lists(db: AsyncSession, run: Run) -> None:
    """Delete cards whose list is neither the run's draft nor a finalized list (crashed attempts)."""
    finalized = select(RunDocument.version).where(
        RunDocument.session_id == run.session_id, RunDocument.session_key == TASKS_KEY
    )
    query = delete(Task).where(Task.run_id == run.session_id, Task.list_no.not_in(finalized))
    if run.draft_list_no is not None:
        query = query.where(Task.list_no != run.draft_list_no)
    await db.execute(query)


async def count_edited(db: AsyncSession, run: Run) -> int:
    """Edited cards in the draft list."""
    if not run.draft_list_no:
        return 0
    return await db.scalar(select(func.count()).where(
        Task.run_id == run.session_id, Task.list_no == run.draft_list_no, Task.is_edited.is_(True),
    ))


async def counts(db: AsyncSession, runs: list[Run]) -> dict[str, TaskCounts]:
    """Draft size and final-list progress per run (runs without lists are absent)."""
    with_lists = [r for r in runs if r.draft_list_no or r.final_list_no]
    if not with_lists:
        return {}
    rows = await db.execute(
        select(Task.run_id, Task.list_no, Task.item_type, Task.status, func.count())
        .where(Task.run_id.in_([r.session_id for r in with_lists]))
        .group_by(Task.run_id, Task.list_no, Task.item_type, Task.status)
    )
    by_run: dict[str, list[tuple]] = {}
    for run_id, list_no, item_type, status, n in rows:
        by_run.setdefault(run_id, []).append((list_no, item_type, status, n))

    result = {}
    for run in with_lists:
        rows_of_run = by_run.get(run.session_id, [])
        final = [(t, s, n) for list_no, t, s, n in rows_of_run if list_no == run.final_list_no and t in BOARD_TYPES]
        result[run.session_id] = TaskCounts(
            draft=sum(n for list_no, _, _, n in rows_of_run if list_no == run.draft_list_no),
            done=sum(n for _, s, n in final if s == "done"),
            total=sum(n for _, _, n in final),
        )
    return result
