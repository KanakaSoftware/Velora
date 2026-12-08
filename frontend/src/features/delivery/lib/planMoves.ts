import type { TaskOut } from '@/types/api';
import { VALID_PARENTS } from '../constants';

/** Where a moved item lands: its new parent and its 0-based place among the new siblings. */
export interface PlanPlace {
  parentId: string | null;
  position: number;
}

function siblingIds(tasks: readonly TaskOut[], parentId: string | null, excludeId: string): string[] {
  return tasks
    .filter((task) => task.parent_id === parentId && task.id !== excludeId)
    .sort((a, b) => a.position - b.position)
    .map((task) => task.id);
}

function currentPlace(tasks: readonly TaskOut[], task: TaskOut): PlanPlace {
  const siblings = tasks
    .filter((candidate) => candidate.parent_id === task.parent_id)
    .sort((a, b) => a.position - b.position);
  return { parentId: task.parent_id, position: siblings.indexOf(task) };
}

function targetPlace(tasks: readonly TaskOut[], active: TaskOut, over: TaskOut): PlanPlace | null {
  if (over.item_type === active.item_type) {
    const position = siblingIds(tasks, over.parent_id, active.id).indexOf(over.id);
    return { parentId: over.parent_id, position };
  }
  if (VALID_PARENTS[active.item_type].includes(over.item_type)) {
    return { parentId: over.id, position: siblingIds(tasks, over.id, active.id).length };
  }
  return null;
}

/**
 * Where dropping `activeId` on `overId` puts it, or `null` when the drop does nothing.
 * A row of the same level takes the item just before it; a valid parent row takes it as its last child.
 */
export function dropTarget(tasks: readonly TaskOut[], activeId: string, overId: string): PlanPlace | null {
  const active = tasks.find((task) => task.id === activeId);
  const over = tasks.find((task) => task.id === overId);
  if (!active || !over || active.id === over.id) return null;
  const target = targetPlace(tasks, active, over);
  if (!target) return null;
  const current = currentPlace(tasks, active);
  const unchanged = target.parentId === current.parentId && target.position === current.position;
  return unchanged ? null : target;
}

/** The list with `id` moved to `place`; both the old and the new siblings are renumbered from 0. */
export function moveTask(tasks: readonly TaskOut[], id: string, place: PlanPlace): TaskOut[] {
  const moving = tasks.find((task) => task.id === id);
  if (!moving) return [...tasks];
  const oldSiblings = siblingIds(tasks, moving.parent_id, id);
  const newSiblings = siblingIds(tasks, place.parentId, id);
  newSiblings.splice(place.position, 0, id);
  return tasks.map((task) => {
    const newIndex = newSiblings.indexOf(task.id);
    if (newIndex !== -1) return { ...task, parent_id: place.parentId, position: newIndex };
    const oldIndex = oldSiblings.indexOf(task.id);
    return oldIndex === -1 ? task : { ...task, position: oldIndex };
  });
}
