"""Deterministic scheduler: planned dates for the leaf cards of a task list (no LLM)."""

import heapq
import math
from datetime import date, timedelta

from app.core.constants import HOURS_PER_DAY
from app.db.models import Task


def next_working_day(d: date) -> date:
    """d itself when it is Monday–Friday, else the following Monday."""
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def add_working_days(d: date, n: int) -> date:
    """The working day n working days after d (d must be a working day)."""
    while n > 0:
        d = next_working_day(d + timedelta(days=1))
        n -= 1
    return d


def working_days_between(first: date, last: date) -> int:
    """Monday–Friday days from first to last, both included; 0 when last is before first."""
    days = 0
    day = first
    while day <= last:
        days += day.weekday() < 5
        day += timedelta(days=1)
    return days


def children_by_parent(cards: list[Task]) -> dict[str | None, list[Task]]:
    """Cards grouped by parent_id (None = epics), each group ordered by position."""
    children: dict[str | None, list[Task]] = {}
    for c in sorted(cards, key=lambda c: c.position):
        children.setdefault(c.parent_id, []).append(c)
    return children


def is_leaf(card: Task, children: dict[str | None, list[Task]]) -> bool:
    """A story, task or sub-task with no children."""
    return card.item_type != "epic" and not children.get(card.id)


def leaves_of(card: Task, children: dict[str | None, list[Task]]) -> list[Task]:
    """The scheduled cards at or under `card`."""
    if is_leaf(card, children):
        return [card]
    return [leaf for kid in children.get(card.id, []) for leaf in leaves_of(kid, children)]


def depth_first(card: Task | None, children: dict[str | None, list[Task]]) -> list[Task]:
    """`card` and its descendants depth-first by position; None = the whole list."""
    kids = [d for kid in children.get(card.id if card else None, []) for d in depth_first(kid, children)]
    return [card, *kids] if card else kids


def overflow_working_days(leaf_ends: list[date], target_end_date: date) -> int:
    """Working days from the day after target_end_date up to the latest leaf end; 0 when it fits."""
    if not leaf_ends:
        return 0
    return working_days_between(target_end_date + timedelta(days=1), max(leaf_ends))


def schedule(
    cards: list[Task], start_date: date, target_end_date: date, hours_per_point: float
) -> tuple[bool, int]:
    """Set planned_start/planned_end on every leaf (others get none); returns
    (schedule_overflow, overflow_working_days)."""
    by_id = {c.id: c for c in cards}
    children = children_by_parent(cards)

    def order_key(card: Task) -> tuple[int, ...]:
        path = []
        while card is not None:
            path.append(card.position)
            card = by_id.get(card.parent_id)
        return tuple(reversed(path))

    leaves = [c for c in depth_first(None, children) if is_leaf(c, children)]
    for c in cards:
        c.planned_start = c.planned_end = None

    def dep_leaves(card: Task) -> set[str]:
        return {leaf.id for dep in card.depends_on if dep in by_id for leaf in leaves_of(by_id[dep], children)}

    preds: dict[str, set[str]] = {}
    for leaf in leaves:
        ids: set[str] = set()
        card = leaf
        while card.item_type != "epic":  # the leaf, its task and its story
            ids |= dep_leaves(card)
            card = by_id[card.parent_id]
        preds[leaf.id] = ids - {leaf.id}

    # Topological order, ties by position. Levels are acyclic on their own, but a story edge
    # and a task edge can still form a cycle; then the earliest remaining leaf goes next.
    remaining = {leaf.id: len(preds[leaf.id]) for leaf in leaves}
    successors: dict[str, list[str]] = {}
    for leaf_id, ids in preds.items():
        for p in ids:
            successors.setdefault(p, []).append(leaf_id)
    ready = [(order_key(by_id[i]), i) for i, n in remaining.items() if n == 0]
    heapq.heapify(ready)
    done: set[str] = set()
    while len(done) < len(leaves):
        if not ready:
            first = min((i for i in remaining if i not in done), key=lambda i: order_key(by_id[i]))
            heapq.heappush(ready, (order_key(by_id[first]), first))
        _, leaf_id = heapq.heappop(ready)
        if leaf_id in done:
            continue
        done.add(leaf_id)
        leaf = by_id[leaf_id]
        earliest = start_date
        ends = [by_id[p].planned_end for p in preds[leaf_id] if by_id[p].planned_end]
        if ends:
            earliest = max(earliest, add_working_days(next_working_day(max(ends)), 1))
        leaf.planned_start = next_working_day(earliest)
        hours = round((leaf.estimate or 0) * hours_per_point, 6)  # 0.3 × 40 must not round up past 12
        days = max(1, math.ceil(hours / HOURS_PER_DAY))
        leaf.planned_end = add_working_days(leaf.planned_start, days - 1)
        for s in successors.get(leaf_id, []):
            remaining[s] -= 1
            if remaining[s] == 0 and s not in done:
                heapq.heappush(ready, (order_key(by_id[s]), s))

    days_late = overflow_working_days([leaf.planned_end for leaf in leaves], target_end_date)
    return days_late > 0, days_late
