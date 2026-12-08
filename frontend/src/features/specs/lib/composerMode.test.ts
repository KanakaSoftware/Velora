import { SPEC_CHANGES_COPY } from '../constants';
import type { ChatEntry } from '@/types/api';
import { composerMode, requestChangesBlockedReason } from './composerMode';

const CHANGE_ROUND: ChatEntry[] = [
  { seq: 5, stage_no: 2, role: 'user', kind: 'feedback', content: 'Add Redis', created_at: '2026-10-01T00:00:00Z' },
];

describe('composerMode', () => {
  it.each(['spec_ready', 'tasks_finalized'] as const)('sends feedback in %s', (status) => {
    expect(composerMode(status)).toEqual({ kind: 'feedback', placeholder: SPEC_CHANGES_COPY.feedbackPlaceholder });
  });

  it('sends an answer while a question waits', () => {
    expect(composerMode('qna_waiting')).toEqual({ kind: 'answer', placeholder: SPEC_CHANGES_COPY.answerPlaceholder });
  });

  it('is thinking while the AI reads the message', () => {
    expect(composerMode('qna_running')).toEqual({ kind: 'thinking', placeholder: SPEC_CHANGES_COPY.thinking });
  });

  it('is updating while the specs are rewritten', () => {
    expect(composerMode('generating_spec')).toEqual({ kind: 'updating', placeholder: SPEC_CHANGES_COPY.waitForSpecs });
  });

  it.each(['generating_tasks', 'tasks_draft'] as const)('waits for Plan review in %s', (status) => {
    expect(composerMode(status)).toEqual({ kind: 'blocked', placeholder: SPEC_CHANGES_COPY.finishPlanReview });
  });

  it('is closed on a failed run', () => {
    expect(composerMode('failed')).toEqual({ kind: 'failed', placeholder: SPEC_CHANGES_COPY.runFailed });
  });
});

describe('requestChangesBlockedReason', () => {
  it.each([
    ['generating_spec', SPEC_CHANGES_COPY.waitForSpecs],
    ['failed', SPEC_CHANGES_COPY.runFailed],
    ['tasks_draft', SPEC_CHANGES_COPY.finishPlanReview],
  ] as const)('is blocked in %s before any change round', (status, reason) => {
    expect(requestChangesBlockedReason(status, [])).toBe(reason);
  });

  it.each(['generating_spec', 'failed'] as const)('opens in %s once a change round exists', (status) => {
    expect(requestChangesBlockedReason(status, CHANGE_ROUND)).toBeNull();
  });

  it('opens when a change can be sent', () => {
    expect(requestChangesBlockedReason('spec_ready', [])).toBeNull();
  });
});
