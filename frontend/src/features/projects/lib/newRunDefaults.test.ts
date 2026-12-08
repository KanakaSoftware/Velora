import type { RunOut } from '@/types/api';
import { nextRunNumber } from './newRunDefaults';

function run(runNumber: number): RunOut {
  return { run_number: runNumber } as RunOut;
}

describe('nextRunNumber', () => {
  it('is 1 for a project with no runs', () => {
    expect(nextRunNumber([])).toBe(1);
  });

  it('numbers after the highest run, even when the list is unordered', () => {
    expect(nextRunNumber([run(2), run(5), run(3)])).toBe(6);
  });
});
