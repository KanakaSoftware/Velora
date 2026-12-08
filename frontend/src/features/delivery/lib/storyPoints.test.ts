import { exampleTasks, makeTask } from '@/test/tasks';
import { buildPlanTree } from './planTree';
import { planTotal, pointsById, roundPoints } from './storyPoints';

function pointsOf(tasks = exampleTasks()) {
  return pointsById(buildPlanTree(tasks));
}

describe('storyPoints', () => {
  it('rolls the example plan up: T-01 = 3, US-01 = 5, the epic = 17', () => {
    const points = pointsOf();

    expect(points.get('T-01')).toBe(3);
    expect(points.get('US-01')).toBe(5);
    expect(points.get('EP-01')).toBe(17);
  });

  it('updates every total above a changed sub-task', () => {
    const tasks = exampleTasks().map((task) => (task.id === 'ST-01' ? { ...task, estimate: 3 } : task));
    const points = pointsOf(tasks);

    expect([points.get('T-01'), points.get('US-01'), points.get('EP-01')]).toEqual([5, 7, 19]);
  });

  it("replaces an item's own value with its first child's", () => {
    const tasks = [...exampleTasks(), makeTask('T-09', 'task', 'US-02', 0, { estimate: 1 })];

    expect(pointsOf(tasks).get('US-02')).toBe(1);
  });

  it('reads a leaf with no estimate as 0', () => {
    const points = pointsOf([makeTask('EP-09', 'epic', null, 0), makeTask('US-09', 'story', 'EP-09', 0)]);

    expect(points.get('EP-09')).toBe(0);
  });

  it('sums the epic totals for the plan', () => {
    expect(planTotal(buildPlanTree(exampleTasks()))).toBe(22);
  });

  it('rounds decimal totals to one decimal place', () => {
    const tasks = [
      makeTask('EP-09', 'epic', null, 0),
      makeTask('T-08', 'task', 'EP-09', 0, { estimate: 0.1 }),
      makeTask('T-09', 'task', 'EP-09', 1, { estimate: 0.2 }),
    ];

    expect(pointsOf(tasks).get('EP-09')).toBe(0.3);
    expect(planTotal(buildPlanTree(tasks))).toBe(0.3);
  });
});

describe('roundPoints', () => {
  it('removes float noise from sums of one-decimal points', () => {
    expect([roundPoints(0.1 + 0.2), roundPoints(0.7 + 0.1 + 0.2), roundPoints(4)]).toEqual([0.3, 1, 4]);
  });
});
