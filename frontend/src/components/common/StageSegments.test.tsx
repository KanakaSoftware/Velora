import { render } from '@testing-library/react';
import type { RunStage, StageState } from '@/types/api';
import { StageSegments } from './StageSegments';

function stages(states: StageState[]) {
  const names: RunStage[] = ['setup', 'questions', 'specs', 'delivery'];
  return names.map((stage, index) => ({ stage, state: states[index] }));
}

function segmentClasses(container: HTMLElement) {
  return Array.from(container.querySelectorAll('[data-state]')).map((segment) => segment.className);
}

describe('StageSegments', () => {
  it('colours each of the four states', () => {
    const { container } = render(<StageSegments stages={stages(['done', 'waiting', 'current', 'todo'])} />);
    const [done, waiting, current, todo] = segmentClasses(container);

    expect(done).toContain('bg-primary');
    expect(waiting).toContain('bg-primary');
    expect(current).toContain('bg-stage-current');
    expect(todo).toContain('bg-border');
  });

  it('draws a delivered run in grey', () => {
    const { container } = render(<StageSegments stages={stages(['done', 'done', 'done', 'done'])} />);

    expect(segmentClasses(container).every((classes) => classes.includes('bg-stage-delivered'))).toBe(true);
  });
});
