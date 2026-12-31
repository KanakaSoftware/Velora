import { NOTES_FALLBACK_TITLE } from '@/constants/composer';
import type { Attachment } from '@/types/attachments';

const BRANCH_SEPARATOR = ' @ ';

/** The name shown on an attachment chip. */
export function attachmentLabel(attachment: Attachment): string {
  if (attachment.kind === 'doc') return attachment.file.name;
  if (attachment.kind === 'notes') return attachment.title.trim() || NOTES_FALLBACK_TITLE;
  return attachment.branch ? `${attachment.name}${BRANCH_SEPARATOR}${attachment.branch}` : attachment.name;
}

/** The uploaded files among the attachments. */
export function attachedFiles(attachments: Attachment[]): File[] {
  return attachments.filter((attachment) => attachment.kind === 'doc').map(({ file }) => file);
}
