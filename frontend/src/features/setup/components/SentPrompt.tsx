import { cn } from '@/lib/utils';
import { SETUP_COPY } from '../constants';

interface Props {
  /** The first request's full text; `''` when only files or a repository were sent. */
  prompt: string;
  className?: string;
}

/** The started run's prompt, read-only and scrollable, under "About this run" */
export function SentPrompt({ prompt, className }: Props) {
  return (
    <div
      role="region"
      aria-label={SETUP_COPY.promptLabel}
      className={cn(
        'max-h-60 overflow-y-auto rounded-card border bg-card px-4 py-3 text-sm wrap-anywhere whitespace-pre-wrap',
        !prompt && 'text-muted-foreground',
        className,
      )}
    >
      {prompt || SETUP_COPY.promptEmpty}
    </div>
  );
}
