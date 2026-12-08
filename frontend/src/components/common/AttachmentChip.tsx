import { X } from 'lucide-react';
import { COMPOSER_COPY } from '@/constants/composer';
import { attachmentLabel } from '@/lib/attachments';
import type { Attachment } from '@/types/attachments';
import { SourceTag } from './SourceTag';

interface Props {
  attachment: Attachment;
  onRemove: (id: string) => void;
}

/** A source tag, its name and a remove button. */
export function AttachmentChip({ attachment, onRemove }: Props) {
  const label = attachmentLabel(attachment);
  return (
    <li className="flex h-8 items-center gap-2 rounded-control bg-muted pr-1.5 pl-2.5 text-sm">
      <SourceTag kind={attachment.kind} />
      <span className="max-w-60 truncate font-medium">{label}</span>
      <button
        type="button"
        onClick={() => onRemove(attachment.id)}
        aria-label={`${COMPOSER_COPY.removeAttachment} ${label}`}
        className="grid size-5.5 place-items-center rounded-tag text-muted-foreground outline-none hover:bg-line-strong/40 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
      >
        <X className="size-3.5" />
      </button>
    </li>
  );
}
