import type { ChatEntry } from '@/types/api';
import { ANSWER_NOTES_COPY } from '../constants';
import { notSavedNote, savedTags } from './answerNotes';

function answer(extra: Partial<ChatEntry>): ChatEntry {
  return {
    seq: 2, stage_no: 1, role: 'user', kind: 'answer', content: 'Yes',
    created_at: '2026-10-01T00:00:00Z', ...extra,
  };
}

describe('savedTags', () => {
  it('tags confirmed assumptions and out-of-scope topics, not plain answers', () => {
    const entry = answer({
      status: 'saved',
      saved: [
        { topic: 'database', value: 'Postgres', status: 'assumption_confirmed' },
        { topic: 'languages', value: 'multi-language', status: 'answered' },
        { topic: 'CI/CD', value: '', status: 'out_of_scope' },
      ],
    });
    expect(savedTags(entry)).toEqual([
      ANSWER_NOTES_COPY.assumptionConfirmed('Postgres'),
      ANSWER_NOTES_COPY.outOfScope('CI/CD'),
    ]);
  });

  it('is empty for an older answer without these fields', () => {
    expect(savedTags(answer({}))).toEqual([]);
  });
});

describe('notSavedNote', () => {
  it('says why nothing was saved', () => {
    expect(notSavedNote(answer({ status: 'not_saved', saved: [], not_saved_reason: 'question' }))).toBe(
      ANSWER_NOTES_COPY.notSaved.question,
    );
    expect(notSavedNote(answer({ status: 'not_saved', saved: [], not_saved_reason: 'invalid' }))).toBe(
      ANSWER_NOTES_COPY.notSaved.invalid,
    );
  });

  it('is null when something was saved, or for an older answer without these fields', () => {
    expect(notSavedNote(answer({ status: 'saved', saved: [], not_saved_reason: null }))).toBeNull();
    expect(notSavedNote(answer({}))).toBeNull();
  });
});
