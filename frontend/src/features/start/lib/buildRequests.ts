import type { SendMessageBody } from '@/types/api';
import type { Attachment, DocAttachment, NotesAttachment, RepoAttachment } from '@/types/attachments';
import { NOTE_ELLIPSIS, NOTE_MAX_LENGTH } from '../constants';
import { composeFirstMessage } from './composeFirstMessage';

/** Cuts `line` to `NOTE_MAX_LENGTH`, ending on a whole word plus an ellipsis; a line with no space is cut hard. */
function cutToNoteLength(line: string): string {
  if (line.length <= NOTE_MAX_LENGTH) return line;
  const lastSpace = line.lastIndexOf(' ', NOTE_MAX_LENGTH - NOTE_ELLIPSIS.length);
  if (lastSpace <= 0) return line.slice(0, NOTE_MAX_LENGTH);
  return `${line.slice(0, lastSpace).trimEnd()}${NOTE_ELLIPSIS}`;
}

/** The run's note: the description's first line, cut to `NOTE_MAX_LENGTH`; `undefined` when there is none. */
export function runNote(text: string): string | undefined {
  const firstLine = text.trim().split('\n')[0].trim();
  return firstLine ? cutToNoteLength(firstLine) : undefined;
}

function ofKind<K extends Attachment['kind']>(attachments: Attachment[], kind: K) {
  return attachments.filter((attachment): attachment is Extract<Attachment, { kind: K }> => attachment.kind === kind);
}

/** The run's dates, note and point value, which the backend takes only with the first message. */
export interface RunSetup {
  startDate: string;
  endDate: string;
  note?: string;
  /** Left out, the backend uses its default. */
  hoursPerPoint?: number;
}

/** The multipart fields of the first `POST /runs/{id}/messages`. */
export function buildMessageBody(text: string, attachments: Attachment[], setup: RunSetup): SendMessageBody {
  const notes: NotesAttachment[] = ofKind(attachments, 'notes');
  const docs: DocAttachment[] = ofKind(attachments, 'doc');
  const repo: RepoAttachment | undefined = ofKind(attachments, 'repo')[0];
  return {
    start_date: setup.startDate,
    target_end_date: setup.endDate,
    note: setup.note,
    hours_per_point: setup.hoursPerPoint,
    message: composeFirstMessage(text, notes) || undefined,
    files: docs.map(({ file }) => file),
    repo_url: repo?.url,
    repo_branch: repo?.branch,
    repo_token: repo?.token,
  };
}
