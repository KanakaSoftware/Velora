import type { RunOut } from '@/types/api';

/** The number New run previews: one after the highest. The backend's returned `run_number` is what later screens use. */
export function nextRunNumber(runs: RunOut[]): number {
  return Math.max(0, ...runs.map(({ run_number }) => run_number)) + 1;
}
