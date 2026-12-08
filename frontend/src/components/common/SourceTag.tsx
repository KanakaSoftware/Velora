import { SOURCE_TAGS } from '@/constants/composer';
import { cn } from '@/lib/utils';
import type { AttachmentKind } from '@/types/attachments';

const TAG_COLORS: Record<AttachmentKind, string> = {
  notes: 'text-source-notes',
  doc: 'text-source-doc',
  repo: 'text-source-repo',
};

/** Mono `NOTES` / `DOC` / `REPO` label. */
export function SourceTag({ kind }: { kind: AttachmentKind }) {
  return <span className={cn('font-mono text-[10px] font-medium tracking-wider', TAG_COLORS[kind])}>{SOURCE_TAGS[kind]}</span>;
}
