import type { ChatEntry, RunStatus } from '@/types/api';
import { SPEC_CHANGES_COPY } from '../constants';
import { changeThread } from './changeThread';

/** `thinking`: the AI is reading the message and may ask a question; `updating`: it is rewriting the specs. */
export type ComposerKind = 'feedback' | 'answer' | 'thinking' | 'updating' | 'blocked' | 'failed';

export interface ComposerMode {
  kind: ComposerKind;
  placeholder: string;
}

const MODES: Record<ComposerKind, ComposerMode> = {
  feedback: { kind: 'feedback', placeholder: SPEC_CHANGES_COPY.feedbackPlaceholder },
  answer: { kind: 'answer', placeholder: SPEC_CHANGES_COPY.answerPlaceholder },
  thinking: { kind: 'thinking', placeholder: SPEC_CHANGES_COPY.thinking },
  updating: { kind: 'updating', placeholder: SPEC_CHANGES_COPY.waitForSpecs },
  blocked: { kind: 'blocked', placeholder: SPEC_CHANGES_COPY.finishPlanReview },
  failed: { kind: 'failed', placeholder: SPEC_CHANGES_COPY.runFailed },
};

// Specs is locked while a run is `created`, so that row is never shown.
const KIND_BY_STATUS: Record<RunStatus, ComposerKind> = {
  created: 'thinking',
  qna_running: 'thinking',
  qna_waiting: 'answer',
  generating_spec: 'updating',
  spec_ready: 'feedback',
  generating_tasks: 'blocked',
  tasks_draft: 'blocked',
  tasks_finalized: 'feedback',
  failed: 'failed',
};

/** What the Spec changes composer sends in each run status. */
export function composerMode(status: RunStatus): ComposerMode {
  return MODES[KIND_BY_STATUS[status]];
}

/**
 * Why Request changes is disabled: with no change rounds yet and a locked composer, the panel would
 * have nothing to show or do. `null` when it can open.
 */
export function requestChangesBlockedReason(status: RunStatus, messages: ChatEntry[]): string | null {
  const mode = composerMode(status);
  if (mode.kind === 'feedback' || changeThread(messages).length > 0) return null;
  return mode.placeholder;
}
