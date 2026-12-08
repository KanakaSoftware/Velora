import type { ChatEntry } from '@/types/api';
import { isModelErrorCode, latestError } from './latestError';

function entry(seq: number, fields: Partial<ChatEntry>): ChatEntry {
  return { seq, stage_no: 1, role: 'system', kind: 'output', content: '', created_at: '', ...fields };
}

describe('latestError', () => {
  it('returns the newest error entry, or null', () => {
    const first = entry(1, { kind: 'error', error_code: 'interrupted' });
    const second = entry(3, { kind: 'error', error_code: 'model_error' });

    expect(latestError([first, entry(2, { kind: 'output' }), second, entry(4, { kind: 'feedback' })])).toBe(second);
    expect(latestError([entry(1, { kind: 'output' })])).toBeNull();
  });
});

describe('isModelErrorCode', () => {
  it('is true only for the two model codes', () => {
    expect(isModelErrorCode('model_error')).toBe(true);
    expect(isModelErrorCode('model_output_error')).toBe(true);
    expect(isModelErrorCode('spec_failed')).toBe(false);
    expect(isModelErrorCode(undefined)).toBe(false);
  });
});
