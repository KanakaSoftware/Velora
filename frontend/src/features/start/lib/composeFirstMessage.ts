import { NOTES_FALLBACK_TITLE } from '@/constants/composer';
import type { NotesAttachment } from '@/types/attachments';

const SECTION_SEPARATOR = '\n\n';
const HEADING_TITLE_SEPARATOR = ' — ';

function noteSection({ title, text }: NotesAttachment): string {
  const trimmedTitle = title.trim();
  const heading = `## ${NOTES_FALLBACK_TITLE}${trimmedTitle ? `${HEADING_TITLE_SEPARATOR}${trimmedTitle}` : ''}`;
  return `${heading}\n${text.trim()}`;
}

/** The first message: the description, then each meeting note under its own heading. */
export function composeFirstMessage(text: string, notes: NotesAttachment[]): string {
  return [text.trim(), ...notes.map(noteSection)].filter(Boolean).join(SECTION_SEPARATOR);
}
