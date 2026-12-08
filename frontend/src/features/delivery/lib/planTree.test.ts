import { exampleTasks, makeTask } from '@/test/tasks';
import { buildPlanTree, descendantCount, findNode, visibleRows } from './planTree';

describe('planTree', () => {
  it('nests by parent and orders siblings by position', () => {
    const tasks = [makeTask('EP-02', 'epic', null, 1), makeTask('EP-01', 'epic', null, 0)];

    expect(buildPlanTree(tasks).map((node) => node.task.id)).toEqual(['EP-01', 'EP-02']);
  });

  it('counts every descendant', () => {
    const roots = buildPlanTree(exampleTasks());

    expect(descendantCount(findNode(roots, 'US-01')!)).toBe(4);
    expect(descendantCount(findNode(roots, 'EP-01')!)).toBe(9);
  });

  it('lists only rows under open parents, with their depth', () => {
    const rows = visibleRows(buildPlanTree(exampleTasks()), new Set(['EP-01', 'US-01']));

    expect(rows.map(({ node, depth }) => `${node.task.id}:${depth}`)).toEqual([
      'EP-01:0',
      'US-01:1',
      'T-01:2',
      'T-02:2',
      'US-02:1',
      'US-03:1',
      'T-03:1',
      'T-04:1',
      'EP-02:0',
    ]);
  });
});
