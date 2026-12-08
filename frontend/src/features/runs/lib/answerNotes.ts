import type { ChatEntry, SavedItem } from '@/types/api';
import { ANSWER_NOTES_COPY } from '../constants';

function savedTag({ topic, value, status }: SavedItem): string | null {
  if (status === 'assumption_confirmed') return ANSWER_NOTES_COPY.assumptionConfirmed(value);
  if (status === 'out_of_scope') return ANSWER_NOTES_COPY.outOfScope(topic);
  return null;
}

/** One tag per confirmed assumption or out-of-scope topic the answer saved; plain answers get none. */
export function savedTags(answer: ChatEntry): string[] {
  return (answer.saved ?? []).map(savedTag).filter((tag): tag is string => tag !== null);
}

/** Why the answer saved nothing, or `null` when it saved something or is an older answer without these fields. */
export function notSavedNote(answer: ChatEntry): string | null {
  if (answer.status !== 'not_saved' || !answer.not_saved_reason) return null;
  return ANSWER_NOTES_COPY.notSaved[answer.not_saved_reason];
}
