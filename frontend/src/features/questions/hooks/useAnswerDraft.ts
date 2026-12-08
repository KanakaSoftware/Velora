import { useSessionStorage } from 'usehooks-ts';
import { answerDraftKey } from '@/constants/storage';

/** An unsent answer, kept in `sessionStorage` per run and question. */
export function useAnswerDraft(runId: string, seq: number) {
  return useSessionStorage(answerDraftKey(runId, seq), '');
}

/** Drops a draft once its answer is sent. */
export function clearAnswerDraft(runId: string, seq: number): void {
  try {
    window.sessionStorage.removeItem(answerDraftKey(runId, seq));
  } catch {
    // Storage can be blocked; the draft is then already unavailable.
  }
}
