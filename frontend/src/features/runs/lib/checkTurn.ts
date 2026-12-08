import type { ChatEntry } from '@/types/api';
import { CHECK_TURN_COPY } from '../constants';

export interface CheckActions {
  acceptLabel: string;
  changeLabel: string;
}

/** The buttons of a check turn (permission, confirm value, conflict), or `null` for any other entry. */
export function checkActions(entry: ChatEntry): CheckActions | null {
  if (entry.kind !== 'question' || !entry.kind_detail || entry.kind_detail === 'question') return null;
  const copy = CHECK_TURN_COPY[entry.kind_detail];
  return { acceptLabel: copy.accept(entry.recommendation ?? ''), changeLabel: copy.change };
}

/** Whether the entry is the Yes/No check asked before the documents are (re)generated. */
export function isFinalCheck(entry: ChatEntry): boolean {
  return entry.kind === 'question' && entry.is_final_check === true;
}
