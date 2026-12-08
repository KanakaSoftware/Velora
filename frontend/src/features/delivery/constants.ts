import type { BoardStatus, PlanLevel, Priority, TaskType } from '@/types/api';
import type { ItemEditField } from './types';

/** Where each level may sit. Drag-and-drop, validation and tests all use this. */
export const VALID_PARENTS: Record<PlanLevel, readonly PlanLevel[]> = {
  epic: [],
  story: ['epic'],
  task: ['story'],
  subtask: ['task'],
};

/** The drawer fields each level edits: the form shows only these, and only these are validated and sent. */
export const EDITABLE_FIELDS: Record<PlanLevel, readonly ItemEditField[]> = {
  epic: ['title', 'description', 'priority'],
  story: ['title', 'points', 'description', 'narrative', 'persona', 'linkedBr', 'priority', 'acceptanceCriteria'],
  task: ['title', 'points', 'description', 'type', 'priority', 'acceptanceCriteria'],
  subtask: ['title', 'points', 'description', 'type', 'priority', 'acceptanceCriteria'],
};

/** How long the drawer's "Saved" note stays after a confirmed save. */
export const SAVED_NOTE_MS = 2000;

export const TITLE_MAX_LENGTH = 300;
export const MAX_STORY_POINTS = 100;
/** Points and their totals keep one decimal place. */
export const STORY_POINT_DECIMALS = 1;

/** Item detail limits, as the backend's `PATCH /tasks/{id}` enforces them. */
export const DESCRIPTION_MAX_LENGTH = 10_000;
export const MAX_ACCEPTANCE_CRITERIA = 50;
export const PERSONA_MAX_LENGTH = 200;
export const LINKED_BR_MAX_LENGTH = 32;

/** Plan row indent: 12px for epics, then 26px per level. */
export const ROW_INDENT_BASE_PX = 12;
export const ROW_INDENT_STEP_PX = 26;
/** Skeleton rows shown while items are generated. */
export const SKELETON_ROW_COUNT = 6;
export const DRAWER_LABEL_COLUMN = '96px';
export const BOARD_COLUMN_MIN_HEIGHT = '360px';
/** A pointer drag starts after this many pixels, so clicks stay clicks. */
export const DRAG_ACTIVATION_DISTANCE_PX = 4;

/** `?changed=` value of the Spec changed filter. */
export const CHANGED_FILTER_ON = '1';
/** Epic filter value that shows every epic. */
export const ALL_EPICS = 'all';

export const BOARD_COLUMN_LABELS: Record<BoardStatus, string> = {
  backlog: 'Backlog',
  to_do: 'To do',
  in_progress: 'In progress',
  in_review: 'In review',
  done: 'Done',
};

export const TASK_TYPE_LABELS: Record<TaskType, string> = {
  frontend: 'Frontend',
  backend: 'Backend',
  database: 'Database',
  api: 'API',
  security: 'Security',
  qa: 'QA',
  devops: 'DevOps',
  documentation: 'Documentation',
};

export const PRIORITY_LABELS: Record<Priority, string> = {
  highest: 'Highest',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  lowest: 'Lowest',
};

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

export const DELIVERY_COPY = {
  planTab: 'Plan',
  boardTab: 'Board',
  boardLocked: "Create the plan's items first",
  planTitle: 'Plan review',
  planSubtitle: 'Nothing is created until you approve',
  proposed: (count: number) => `${count} proposed`,
  points: (points: number) => `${points} pt`,
  regenerate: 'Regenerate',
  regenerateHint: 'Ask for a fresh proposal from the latest specs',
  create: (count: number) => `Create ${count} items`,
  created: 'Created',
  createdBanner: (count: number) => `${count} items added to the board.`,
  viewBoard: 'View board',
  readOnly: 'These items are on the board. Regenerate to propose a new plan.',
  creatingItems: 'Creating items…',
  generationFailed: "We couldn't create the items.",
  retry: 'Retry',
  proposedPlan: 'Proposed plan',
  expandAll: 'Expand all',
  collapseAll: 'Collapse all',
  dragHandle: (key: string) => `Move ${key}`,
  toggleRow: (key: string) => `Expand or collapse ${key}`,
  deleteItem: (key: string) => `Delete ${key}`,
  description: 'Description',
  epicMeta: (count: number) => plural(count, 'item', 'items'),
  sectionMeta: (count: number) => plural(count, 'section', 'sections'),
  titleLabel: 'Title',
  pointsLabel: 'Points',
  save: 'Save',
  saved: 'Saved',
  cancel: 'Cancel',
  titleError: 'Enter a title.',
  pointsError: `Use 0 to ${MAX_STORY_POINTS} points, with at most one decimal place.`,
  deleteTitle: (key: string, count: number) => `Delete ${key} and its ${plural(count, 'item', 'items')}?`,
  delete: 'Delete',
  unlinked: (keys: string[], deletedKey: string) =>
    `${keys.join(', ')} no longer ${keys.length === 1 ? 'depends' : 'depend'} on ${deletedKey}.`,
  // Proposed copy, to confirm (PROGRESS.md, phase 9).
  saveFailed: 'Could not save this change.',
  loadFailed: 'Could not load the items.',
  statusFailed: 'Could not change the status.',
  createFailed: 'Could not create the items.',
  regenerateFailed: 'Could not regenerate the plan.',
  boardTitle: 'Board',
  boardSubtitle: (items: number, epics: number, points: number) =>
    `${items} items across ${plural(epics, 'epic', 'epics')} · ${points} pt`,
  allEpics: 'All epics',
  specChanged: 'Spec changed',
  staleCard: 'A linked spec section changed',
  noEpicItems: 'No items in this epic.',
  noChangedItems: 'No changed items.',
  implements: (count: number) => `Implements ${plural(count, 'spec section', 'spec sections')}`,
  status: 'Status',
  estimate: 'Estimate',
  epic: 'Epic',
  dependsOn: 'Depends on',
  acceptanceCriteria: 'Acceptance criteria',
  stories: 'Stories',
  tasks: 'Tasks',
  subtasks: 'Sub-tasks',
  doneCount: (done: number, total: number) => `${done}/${total} done`,
  specContext: 'Spec context',
  staleSections: 'A linked section changed since these items were created',
  parent: 'Parent',
  openItem: (key: string) => `Open ${key}`,
  type: 'Type',
  noType: 'No type',
  priority: 'Priority',
  noPriority: 'None',
  persona: 'Persona',
  narrative: 'Narrative',
  linkedBr: 'Linked BR',
  addCriterion: 'Add criterion',
  criterionLabel: (n: number) => `Criterion ${n}`,
  removeCriterion: (n: number) => `Remove criterion ${n}`,
  // Proposed copy, to confirm (PROGRESS.md, item drawer).
  tooLong: (max: number) => `Use ${max.toLocaleString('en-US')} characters or fewer.`,
  tooManyCriteria: (max: number) => `Use ${max} criteria or fewer.`,
  sectionLabel: (doc: string, heading: string) => `${doc} › ${heading}`,
} as const;
