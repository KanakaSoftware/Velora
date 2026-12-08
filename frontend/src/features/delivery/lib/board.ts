import { BOARD_STATUSES, type BoardStatus, type TaskOut } from '@/types/api';
import { allNodes, buildPlanTree, type PlanNode } from './planTree';
import { pointsById } from './storyPoints';

export interface BoardCard {
  task: TaskOut;
  epic: TaskOut;
  /** Rolled-up story points. */
  points: number;
}

export interface BoardFilter {
  /** `item_key` of the selected epic, or `null` for every epic. */
  epicKey: string | null;
  /** Only stale items (the Spec changed toggle). */
  changedOnly: boolean;
}

/** Stories, and tasks directly under an epic, are board cards. */
export function isBoardCard(task: TaskOut, tasksById: ReadonlyMap<string, TaskOut>): boolean {
  if (task.item_type === 'story') return true;
  if (task.item_type !== 'task' || !task.parent_id) return false;
  return tasksById.get(task.parent_id)?.item_type === 'epic';
}

function epicOf(task: TaskOut, tasksById: ReadonlyMap<string, TaskOut>): TaskOut | undefined {
  let current: TaskOut | undefined = task;
  while (current && current.item_type !== 'epic') {
    current = current.parent_id ? tasksById.get(current.parent_id) : undefined;
  }
  return current;
}

/** The list's board cards in plan order, each with its epic and rolled-up points. */
export function boardCards(tasks: readonly TaskOut[]): BoardCard[] {
  const tasksById = new Map(tasks.map((task) => [task.id, task]));
  const roots = buildPlanTree(tasks);
  const points = pointsById(roots);
  return allNodes(roots).flatMap(({ task }) => {
    const epic = epicOf(task, tasksById);
    if (!epic || !isBoardCard(task, tasksById)) return [];
    return [{ task, epic, points: points.get(task.id) ?? 0 }];
  });
}

export function filterCards(cards: readonly BoardCard[], { epicKey, changedOnly }: BoardFilter): BoardCard[] {
  return cards.filter(
    ({ task, epic }) => (epicKey === null || epic.item_key === epicKey) && (!changedOnly || task.stale),
  );
}

/** The cards in each status column. */
export function cardsByStatus(cards: readonly BoardCard[]): Record<BoardStatus, BoardCard[]> {
  return Object.fromEntries(
    BOARD_STATUSES.map((status) => [status, cards.filter(({ task }) => task.status === status)]),
  ) as Record<BoardStatus, BoardCard[]>;
}

/** The column a dragged card lands in, or `null` when it's dropped outside the columns or on its own. */
export function dropStatus(task: TaskOut, overId: string | null): BoardStatus | null {
  const status = BOARD_STATUSES.find((candidate) => candidate === overId);
  return status && status !== task.status ? status : null;
}

export interface DrawerItem extends BoardCard {
  /** The story or task it sits under; `undefined` when that's the epic (shown as its own row). */
  parent: TaskOut | undefined;
  /** `item_key` of the board card it sits under (itself for a card), for focus on close. */
  cardKey: string;
}

/** The drawer's item for `?item=`: any story, task or sub-task, plus epics when `epics` is set (Plan review only). */
export function drawerItem(
  tasks: readonly TaskOut[],
  itemKey: string | null,
  { epics = false }: { epics?: boolean } = {},
): DrawerItem | undefined {
  const task = tasks.find(({ item_key }) => item_key === itemKey);
  if (!task || (task.item_type === 'epic' && !epics)) return undefined;
  const tasksById = new Map(tasks.map((candidate) => [candidate.id, candidate]));
  const epic = epicOf(task, tasksById);
  if (!epic) return undefined;
  let card: TaskOut | undefined = task;
  while (card && !isBoardCard(card, tasksById)) card = card.parent_id ? tasksById.get(card.parent_id) : undefined;
  const parent = task.parent_id ? tasksById.get(task.parent_id) : undefined;
  const points = pointsById(buildPlanTree(tasks)).get(task.id) ?? 0;
  return { task, epic, parent: parent === epic ? undefined : parent, cardKey: (card ?? task).item_key, points };
}

/** A card's children in the drawer: a story's tasks with their sub-tasks, or a task's sub-tasks. */
export function cardChildren(tasks: readonly TaskOut[], cardId: string): PlanNode[] {
  return allNodes(buildPlanTree(tasks)).find((node) => node.task.id === cardId)?.children ?? [];
}
