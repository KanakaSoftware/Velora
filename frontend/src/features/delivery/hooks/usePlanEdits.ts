import { useState } from 'react';
import { toast } from 'sonner';
import { useAppDispatch } from '@/store/hooks';
import type { TaskListOut, TaskOut, UpdateTaskBody } from '@/types/api';
import { tasksApi, useDeleteTaskMutation, useUpdateTaskMutation } from '../api/tasksApi';
import { DELIVERY_COPY } from '../constants';
import { moveTask, type PlanPlace } from '../lib/planMoves';

type Recipe = (list: TaskListOut) => void;

function descendantIds(tasks: readonly TaskOut[], id: string): string[] {
  return tasks.filter((task) => task.parent_id === id).flatMap((child) => [child.id, ...descendantIds(tasks, child.id)]);
}

/**
 * Plan review edits: each shows in the cached draft at once and saves in the background.
 * A failed save restores the row and keeps a Retry for it, by item id.
 */
export function usePlanEdits(runId: string) {
  const dispatch = useAppDispatch();
  const [updateTask] = useUpdateTaskMutation();
  const [deleteTask] = useDeleteTaskMutation();
  const [retries, setRetries] = useState<Record<string, () => void>>({});

  function setRetry(id: string, retry: (() => void) | null) {
    setRetries(({ [id]: _previous, ...rest }) => (retry ? { ...rest, [id]: retry } : rest));
  }

  /** Applies `recipe` to the draft, sends the change, and undoes it with a Retry when sending fails. */
  async function apply(id: string, recipe: Recipe, send: () => Promise<unknown>): Promise<boolean> {
    setRetry(id, null);
    const patch = dispatch(tasksApi.util.updateQueryData('getTasks', { runId, list: 'draft' }, recipe));
    try {
      await send();
      return true;
    } catch {
      patch.undo();
      setRetry(id, () => void apply(id, recipe, send));
      return false;
    }
  }

  /** Saves the drawer's edit form; `body` holds only the changed fields. */
  function editDetails(id: string, body: UpdateTaskBody) {
    return apply(
      id,
      (list) => {
        const task = list.tasks.find((candidate) => candidate.id === id);
        if (task) Object.assign(task, body);
      },
      () => updateTask({ taskId: id, body }).unwrap(),
    );
  }

  /** Moves an item; a parent left with no children shows 0 points until one is set. */
  function move(id: string, place: PlanPlace) {
    return apply(
      id,
      (list) => {
        list.tasks = moveTask(list.tasks, id, place);
      },
      () => updateTask({ taskId: id, body: { parent_id: place.parentId ?? undefined, position: place.position } }).unwrap(),
    );
  }

  function remove(task: TaskOut) {
    return apply(
      task.id,
      (list) => {
        const removed = new Set([task.id, ...descendantIds(list.tasks, task.id)]);
        list.tasks = list.tasks.filter(({ id }) => !removed.has(id));
      },
      async () => {
        const { unlinked } = await deleteTask({ runId, taskId: task.id }).unwrap();
        if (unlinked.length === 0) return;
        toast(DELIVERY_COPY.unlinked(unlinked.map(({ item_key }) => item_key), task.item_key));
      },
    );
  }

  return { editDetails, move, remove, retries };
}
