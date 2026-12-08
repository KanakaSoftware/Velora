import { X } from 'lucide-react';
import { COMPOSER_COPY } from '@/constants/composer';
import type { AttachmentKind } from '@/types/attachments';
import { SourceTag } from './SourceTag';

interface Props {
  kind: AttachmentKind;
  name: string;
  /** Shows a remove button when given. */
  onRemove?: () => void;
}

/** One line of a sources list: tag, name and an optional remove button. */
export function SourceRow({ kind, name, onRemove }: Props) {
  return (
    <li className="flex items-center gap-3 border-t px-4 py-3 first:border-t-0">
      <SourceTag kind={kind} />
      <span className="min-w-0 flex-1 truncate font-medium">{name}</span>
      {onRemove && (
        <button
          type="button"
          onClick={onRemove}
          aria-label={`${COMPOSER_COPY.removeAttachment} ${name}`}
          className="grid size-7 place-items-center rounded-tag text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
        >
          <X className="size-4" />
        </button>
      )}
    </li>
  );
}
