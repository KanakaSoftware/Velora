import type { ChatEntry } from '@/types/api';
import { failedGeneration } from './generationFailed';

function entry(seq: number, fields: Partial<ChatEntry>): ChatEntry {
  return { seq, stage_no: 1, role: 'system', kind: 'output', content: '', created_at: '', ...fields };
}

const SPECS_OUTPUT = entry(1, { kind: 'output' });
const TASKS_FAILED = entry(2, { kind: 'error', error_code: 'tasks_failed' });
const MODEL_ERROR = entry(2, { kind: 'error', error_code: 'model_error' });
const MODEL_OUTPUT_ERROR = entry(2, { kind: 'error', error_code: 'model_output_error' });

describe('failedGeneration', () => {
  it('returns the latest output or error when it is a generation failure', () => {
    expect(failedGeneration([SPECS_OUTPUT, TASKS_FAILED], false)).toBe(TASKS_FAILED);
    expect(failedGeneration([SPECS_OUTPUT, MODEL_ERROR], false)).toBe(MODEL_ERROR);
    expect(failedGeneration([SPECS_OUTPUT, MODEL_OUTPUT_ERROR], false)).toBe(MODEL_OUTPUT_ERROR);
  });

  it('is null once a later output exists, or without a failure', () => {
    expect(failedGeneration([SPECS_OUTPUT, TASKS_FAILED, entry(3, { kind: 'output', task_count: 24 })], false)).toBeNull();
    expect(failedGeneration([SPECS_OUTPUT], false)).toBeNull();
    expect(failedGeneration([], false)).toBeNull();
  });

  it('ignores other errors and chat kinds after the failure', () => {
    expect(failedGeneration([TASKS_FAILED, entry(3, { kind: 'feedback' })], false)).toBe(TASKS_FAILED);
    expect(failedGeneration([entry(1, { kind: 'error', error_code: 'spec_failed' })], false)).toBeNull();
  });

  it('ignores a change dropped because the model could not read its files', () => {
    const dropped = entry(3, { kind: 'error', error_code: 'files_unreadable' });
    expect(failedGeneration([SPECS_OUTPUT, dropped], false)).toBeNull();
    expect(failedGeneration([TASKS_FAILED, dropped], false)).toBe(TASKS_FAILED);
  });

  it("leaves a failed run's model error to Specs", () => {
    expect(failedGeneration([SPECS_OUTPUT, MODEL_ERROR], true)).toBeNull();
    expect(failedGeneration([SPECS_OUTPUT, TASKS_FAILED], true)).toBe(TASKS_FAILED);
  });
});
