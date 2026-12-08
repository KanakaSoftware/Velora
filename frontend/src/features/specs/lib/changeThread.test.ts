import type { ChatEntry } from '@/types/api';
import { changeThread } from './changeThread';

function entry(seq: number, kind: ChatEntry['kind'], stage_no: number): ChatEntry {
  return { seq, stage_no, role: 'user', kind, content: `${kind} ${seq}`, created_at: '2026-10-01T00:00:00Z' };
}

describe('changeThread', () => {
  it('groups feedback rounds by stage and labels each one', () => {
    const thread = changeThread([
      entry(1, 'request', 1),
      entry(2, 'question', 1),
      entry(3, 'output', 1),
      entry(4, 'feedback', 2),
      entry(5, 'question', 2),
      entry(6, 'answer', 2),
      entry(7, 'output', 2),
      entry(8, 'feedback', 3),
      entry(9, 'error', 3),
    ]);
    expect(thread.map(({ label, entries }) => [label, entries.map(({ seq }) => seq)])).toEqual([
      ['Change 1', [4, 5, 6, 7]],
      ['Change 2', [8, 9]],
    ]);
  });

  it('is empty before the first change', () => {
    expect(changeThread([entry(1, 'request', 1), entry(2, 'output', 1)])).toEqual([]);
  });
});
