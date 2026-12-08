import { exampleTasks, makeTask } from '@/test/tasks';
import { boardCards, cardChildren, drawerItem, dropStatus, filterCards, isBoardCard } from './board';

function byId(tasks = exampleTasks()) {
  return new Map(tasks.map((task) => [task.id, task]));
}

describe('isBoardCard', () => {
  const tasks = byId();

  it('makes stories and tasks directly under an epic cards', () => {
    expect(isBoardCard(tasks.get('US-01')!, tasks)).toBe(true);
    expect(isBoardCard(tasks.get('T-03')!, tasks)).toBe(true);
  });

  it("leaves out epics, a story's tasks and sub-tasks", () => {
    expect(isBoardCard(tasks.get('EP-01')!, tasks)).toBe(false);
    expect(isBoardCard(tasks.get('T-01')!, tasks)).toBe(false);
    expect(isBoardCard(tasks.get('ST-01')!, tasks)).toBe(false);
  });
});

describe('boardCards', () => {
  it('gives each card its epic and rolled-up points, in plan order', () => {
    const cards = boardCards(exampleTasks());

    expect(cards.map((card) => card.task.id)).toEqual(['US-01', 'US-02', 'US-03', 'T-03', 'T-04', 'US-04']);
    expect(cards[0].epic.id).toBe('EP-01');
    expect(cards[0].points).toBe(5);
  });

  it('filters by epic key and by stale items', () => {
    const tasks = exampleTasks().map((task) => (task.id === 'US-03' ? { ...task, stale: true } : task));
    const cards = boardCards(tasks);

    expect(filterCards(cards, { epicKey: 'EP-02', changedOnly: false }).map((card) => card.task.id)).toEqual(['US-04']);
    expect(filterCards(cards, { epicKey: null, changedOnly: true }).map((card) => card.task.id)).toEqual(['US-03']);
  });
});

describe('cardChildren', () => {
  it("lists a story's tasks with their sub-tasks nested", () => {
    const children = cardChildren(exampleTasks(), 'US-01');

    expect(children.map((child) => [child.task.id, child.children.map((sub) => sub.task.id)])).toEqual([
      ['T-01', ['ST-01', 'ST-02']],
      ['T-02', []],
    ]);
  });

  it("lists a top-level task's sub-tasks", () => {
    const tasks = [...exampleTasks(), makeTask('ST-09', 'subtask', 'T-03', 0, { estimate: 1 })];

    expect(cardChildren(tasks, 'T-03').map((child) => child.task.id)).toEqual(['ST-09']);
  });
});

describe('drawerItem', () => {
  const summary = (key: string) => {
    const item = drawerItem(exampleTasks(), key);
    return item && [item.task.id, item.epic.id, item.parent?.id ?? null, item.cardKey, item.points];
  };

  it('opens a story, with no parent, as its own card', () => {
    expect(summary('US-01')).toEqual(['US-01', 'EP-01', null, 'US-01', 5]);
  });

  it("opens a story's task and sub-task, under the story's card", () => {
    expect(summary('T-01')).toEqual(['T-01', 'EP-01', 'US-01', 'US-01', 3]);
    expect(summary('ST-02')).toEqual(['ST-02', 'EP-01', 'T-01', 'US-01', 2]);
  });

  it('opens a task directly under an epic as its own card', () => {
    expect(summary('T-03')).toEqual(['T-03', 'EP-01', null, 'T-03', 2]);
  });

  it('opens nothing for an epic, an unknown key or no key', () => {
    expect(drawerItem(exampleTasks(), 'EP-01')).toBeUndefined();
    expect(drawerItem(exampleTasks(), 'US-99')).toBeUndefined();
    expect(drawerItem(exampleTasks(), null)).toBeUndefined();
  });

  it('opens an epic when epics are allowed (Plan review), as its own epic with its total', () => {
    const item = drawerItem(exampleTasks(), 'EP-01', { epics: true });

    expect(item && [item.task.id, item.epic.id, item.parent, item.cardKey, item.points]).toEqual([
      'EP-01',
      'EP-01',
      undefined,
      'EP-01',
      17,
    ]);
  });
});

describe('dropStatus', () => {
  const task = makeTask('US-01', 'story', 'EP-01', 0);

  it('gives the column a card is dropped on', () => {
    expect(dropStatus(task, 'in_progress')).toBe('in_progress');
  });

  it('ignores a drop on its own column, outside the columns or on an unknown target', () => {
    expect(dropStatus(task, 'backlog')).toBeNull();
    expect(dropStatus(task, null)).toBeNull();
    expect(dropStatus(task, 'US-02')).toBeNull();
  });
});
