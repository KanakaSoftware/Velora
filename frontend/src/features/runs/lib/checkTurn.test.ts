import type { ChatEntry } from '@/types/api';
import { CHECK_TURN_COPY } from '../constants';
import { checkActions, isFinalCheck } from './checkTurn';

function question(extra: Partial<ChatEntry>): ChatEntry {
  return {
    seq: 1, stage_no: 1, role: 'ai', kind: 'question', content: 'Which database?',
    created_at: '2026-10-01T00:00:00Z', recommendation: 'Postgres', ...extra,
  };
}

describe('checkActions', () => {
  it('labels each check turn, naming the kept value on a conflict', () => {
    expect(checkActions(question({ kind_detail: 'permission' }))).toEqual({
      acceptLabel: CHECK_TURN_COPY.permission.accept(''),
      changeLabel: CHECK_TURN_COPY.permission.change,
    });
    expect(checkActions(question({ kind_detail: 'confirm_value' }))?.changeLabel).toBe(
      CHECK_TURN_COPY.confirm_value.change,
    );
    expect(checkActions(question({ kind_detail: 'conflict' }))?.acceptLabel).toBe('Keep Postgres');
  });

  it('is null for a normal question, an older question with no kind_detail, and other kinds', () => {
    expect(checkActions(question({ kind_detail: 'question' }))).toBeNull();
    expect(checkActions(question({}))).toBeNull();
    expect(checkActions(question({ kind: 'reply', kind_detail: 'permission' }))).toBeNull();
  });
});

describe('isFinalCheck', () => {
  it('is true only for a question flagged as the final check', () => {
    expect(isFinalCheck(question({ kind_detail: 'question', is_final_check: true }))).toBe(true);
    expect(isFinalCheck(question({ kind_detail: 'question', is_final_check: false }))).toBe(false);
    expect(isFinalCheck(question({}))).toBe(false);
    expect(isFinalCheck(question({ kind: 'reply', is_final_check: true }))).toBe(false);
  });
});
