import type { ChatEntry } from '@/types/api';
import { stageOneQna } from './stageOneQna';

function entry(seq: number, kind: ChatEntry['kind'], stage_no = 1): ChatEntry {
  return {
    seq,
    stage_no,
    role: kind === 'question' ? 'ai' : 'user',
    kind,
    content: `${kind} ${seq}`,
    created_at: '2026-10-01T00:00:00Z',
  };
}

const MESSAGES = [entry(1, 'request'), entry(2, 'question'), entry(3, 'answer'), entry(4, 'question')];

describe('stageOneQna', () => {
  it('pairs answered questions newest first and opens the last one', () => {
    const { pending, answered } = stageOneQna(
      [...MESSAGES, entry(5, 'answer'), entry(6, 'question')],
      'qna_waiting',
      1,
    );
    expect(pending?.seq).toBe(6);
    expect(answered.map(({ question }) => question.seq)).toEqual([4, 2]);
  });

  it('has no open question while the run is reading', () => {
    expect(stageOneQna(MESSAGES, 'qna_running', 1).pending).toBeNull();
  });

  it('ignores feedback-round questions', () => {
    const messages = [...MESSAGES, entry(5, 'answer'), entry(6, 'question', 2)];
    const { pending, answered } = stageOneQna(messages, 'qna_waiting', 2);
    expect(pending).toBeNull();
    expect(answered).toHaveLength(2);
  });
});
