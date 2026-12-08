import type { PlanLevel, TaskOut } from '@/types/api';

/** A draft `TaskOut` for unit tests; the id is the key. */
export function makeTask(
  key: string,
  itemType: PlanLevel,
  parentId: string | null,
  position: number,
  overrides: Partial<TaskOut> = {},
): TaskOut {
  return {
    id: key,
    run_id: 'run-1',
    list_no: 1,
    parent_id: parentId,
    item_type: itemType,
    item_key: key,
    title: key,
    description: null,
    type: null,
    persona: null,
    narrative: null,
    linked_br: null,
    priority: null,
    acceptance_criteria: [],
    spec_refs: [],
    depends_on: [],
    estimate: null,
    status: itemType === 'epic' ? null : 'backlog',
    position,
    is_edited: false,
    stale: false,
    ...overrides,
  };
}

/** An example plan: EP-01 with US-01 (T-01 with two sub-tasks, T-02), US-02, US-03, T-03, T-04, plus EP-02. */
export function exampleTasks(): TaskOut[] {
  return [
    makeTask('EP-01', 'epic', null, 0),
    makeTask('US-01', 'story', 'EP-01', 0),
    makeTask('T-01', 'task', 'US-01', 0),
    makeTask('ST-01', 'subtask', 'T-01', 0, { estimate: 1 }),
    makeTask('ST-02', 'subtask', 'T-01', 1, { estimate: 2 }),
    makeTask('T-02', 'task', 'US-01', 1, { estimate: 2 }),
    makeTask('US-02', 'story', 'EP-01', 1, { estimate: 3 }),
    makeTask('US-03', 'story', 'EP-01', 2, { estimate: 5 }),
    makeTask('T-03', 'task', 'EP-01', 3, { estimate: 2 }),
    makeTask('T-04', 'task', 'EP-01', 4, { estimate: 2 }),
    makeTask('EP-02', 'epic', null, 1),
    makeTask('US-04', 'story', 'EP-02', 0, { estimate: 5 }),
  ];
}
