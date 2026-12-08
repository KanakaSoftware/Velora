import type { ChatEntry } from '@/types/api';
import { SPEC_CHANGES_COPY } from '../constants';

/** Stage 1 is the first request; each later stage is one feedback round. */
const FIRST_CHANGE_STAGE_NO = 2;

export interface ChangeGroup {
  stageNo: number;
  label: string;
  entries: ChatEntry[];
}

/** Feedback-round entries grouped by stage, oldest first, each labelled `Change {stage_no − 1}`. */
export function changeThread(messages: ChatEntry[]): ChangeGroup[] {
  return messages
    .filter(({ stage_no }) => stage_no >= FIRST_CHANGE_STAGE_NO)
    .reduce<ChangeGroup[]>((groups, entry) => {
      const last = groups.at(-1);
      if (last?.stageNo === entry.stage_no) {
        last.entries.push(entry);
        return groups;
      }
      const label = SPEC_CHANGES_COPY.changeDivider(entry.stage_no - 1);
      return [...groups, { stageNo: entry.stage_no, label, entries: [entry] }];
    }, []);
}
