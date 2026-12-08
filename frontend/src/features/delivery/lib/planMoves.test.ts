import type { TaskOut } from '@/types/api';
import { exampleTasks } from '@/test/tasks';
import { dropTarget, moveTask } from './planMoves';

function placeOf(tasks: TaskOut[], id: string) {
  const task = tasks.find((candidate) => candidate.id === id)!;
  return { parentId: task.parent_id, position: task.position };
}

function childrenOf(tasks: TaskOut[], parentId: string) {
  return tasks
    .filter((task) => task.parent_id === parentId)
    .sort((a, b) => a.position - b.position)
    .map((task) => task.id);
}

describe('dropTarget', () => {
  const tasks = exampleTasks();

  it('places an item just before a row of the same level, under that row’s parent', () => {
    expect(dropTarget(tasks, 'US-04', 'US-02')).toEqual({ parentId: 'EP-01', position: 1 });
    expect(dropTarget(tasks, 'US-01', 'US-03')).toEqual({ parentId: 'EP-01', position: 1 });
  });

  it("adds an item as a valid parent's last child", () => {
    expect(dropTarget(tasks, 'US-01', 'EP-02')).toEqual({ parentId: 'EP-02', position: 1 });
    expect(dropTarget(tasks, 'T-03', 'US-02')).toEqual({ parentId: 'US-02', position: 0 });
  });

  it('reorders epics among epics', () => {
    expect(dropTarget(tasks, 'EP-02', 'EP-01')).toEqual({ parentId: null, position: 0 });
  });

  it('does nothing on an invalid target, on itself or when the place is unchanged', () => {
    expect(dropTarget(tasks, 'ST-01', 'EP-01')).toBeNull();
    expect(dropTarget(tasks, 'EP-01', 'US-01')).toBeNull();
    expect(dropTarget(tasks, 'US-01', 'US-01')).toBeNull();
    expect(dropTarget(tasks, 'US-01', 'US-02')).toBeNull();
  });
});

describe('moveTask', () => {
  it('moves an item to another parent and renumbers both sets of siblings', () => {
    const moved = moveTask(exampleTasks(), 'US-01', { parentId: 'EP-02', position: 1 });

    expect(childrenOf(moved, 'EP-01')).toEqual(['US-02', 'US-03', 'T-03', 'T-04']);
    expect(childrenOf(moved, 'EP-02')).toEqual(['US-04', 'US-01']);
    expect(moved.filter((task) => task.parent_id === 'EP-01').map((task) => task.position)).toEqual([0, 1, 2, 3]);
  });

  it('reorders within the same parent', () => {
    const moved = moveTask(exampleTasks(), 'US-03', { parentId: 'EP-01', position: 0 });

    expect(childrenOf(moved, 'EP-01')).toEqual(['US-03', 'US-01', 'US-02', 'T-03', 'T-04']);
  });

  it('keeps the children with their parent', () => {
    const moved = moveTask(exampleTasks(), 'US-01', { parentId: 'EP-02', position: 1 });

    expect(placeOf(moved, 'T-01')).toEqual({ parentId: 'US-01', position: 0 });
  });
});
