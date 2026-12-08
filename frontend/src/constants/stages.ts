import type { RunStage } from '@/types/api';

export const STEPPER_COPY = {
  done: 'Done',
} as const;

/** Display names of the four run stages. */
export const STAGE_NAMES: Record<RunStage, string> = {
  setup: 'Setup',
  questions: 'Pick my Brain',
  specs: 'Specs',
  delivery: 'Delivery',
};
