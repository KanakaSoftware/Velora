import { START_COPY } from '../constants';
import type { Attachment } from '@/types/attachments';

function sourceStep(attachment: Attachment): string {
  if (attachment.kind === 'repo') return START_COPY.steps.repo(attachment.name);
  if (attachment.kind === 'doc') return START_COPY.steps.doc(attachment.file.name);
  return START_COPY.steps.notes;
}

/** The "Getting it ready" rows, built from what was sent. */
export function buildProgressSteps(hasDescription: boolean, attachments: Attachment[]): string[] {
  return [
    hasDescription ? START_COPY.steps.description : START_COPY.steps.noDescription,
    ...attachments.map(sourceStep),
    START_COPY.steps.question,
  ];
}
