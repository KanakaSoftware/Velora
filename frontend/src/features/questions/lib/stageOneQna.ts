import type { ChatEntry, RunStatus } from '@/types/api';

const FIRST_STAGE_NO = 1;

export interface AnsweredPair {
  question: ChatEntry;
  answer: ChatEntry;
}

export interface StageOneQna {
  /** The open question: the last stage-1 question with no answer after it, while the run waits. */
  pending: ChatEntry | null;
  /** Newest first. */
  answered: AnsweredPair[];
}

/** Pick my Brain's stage-1 questions and answers. */
export function stageOneQna(messages: ChatEntry[], status: RunStatus, stageNo: number): StageOneQna {
  const entries = messages.filter(
    ({ stage_no, kind }) => stage_no === FIRST_STAGE_NO && (kind === 'question' || kind === 'answer'),
  );
  const answered: AnsweredPair[] = [];
  let open: ChatEntry | null = null;
  entries.forEach((entry) => {
    if (entry.kind === 'question') {
      open = entry;
      return;
    }
    if (open) answered.push({ question: open, answer: entry });
    open = null;
  });
  const isWaiting = status === 'qna_waiting' && stageNo === FIRST_STAGE_NO;
  return { pending: isWaiting ? open : null, answered: answered.reverse() };
}
