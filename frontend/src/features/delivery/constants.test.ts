import { VALID_PARENTS } from './constants';

describe('VALID_PARENTS', () => {
  it('lets a task sit only under a story, as the backend does', () => {
    expect(VALID_PARENTS.task).toEqual(['story']);
  });

  it("doesn't let a story sit under a story", () => {
    expect(VALID_PARENTS.story).not.toContain('story');
  });

  it('keeps epics at the top and sub-tasks under tasks', () => {
    expect(VALID_PARENTS.epic).toEqual([]);
    expect(VALID_PARENTS.subtask).toEqual(['task']);
  });
});
