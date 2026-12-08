import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import type { SectionStatus } from '../lib/sectionStatus';

function StatusLine({ status }: { status: SectionStatus }) {
  if (status.tone === 'pending') {
    return (
      <span className="rounded-full bg-warn-soft px-2 py-0.5 text-xs font-medium text-warn-soft-foreground">{status.text}</span>
    );
  }
  return (
    <span className="flex min-w-0 items-center gap-1.75 text-sm">
      {status.tone === 'saved' && <span aria-hidden className="size-1.75 shrink-0 rounded-full bg-success" />}
      <span className={status.tone === 'saved' ? 'truncate' : 'truncate text-muted-foreground'}>{status.text}</span>
    </span>
  );
}

interface Props {
  id: string;
  title: string;
  /** A line under the header. */
  hint?: string;
  status?: SectionStatus | null;
  /** At the right of the header, e.g. Edit on a collapsed card. */
  action?: ReactNode;
  /** Omitted for a collapsed card, which is its header only. */
  children?: ReactNode;
}

/** A Settings card: the title and its status in the header, then the body. */
export function SettingsCard({ id, title, hint, status, action, children }: Props) {
  const headingId = `${id}-title`;
  return (
    <section aria-labelledby={headingId} className="rounded-card border bg-card">
      <header className={cn('flex flex-wrap items-center gap-2.5 px-5 py-4', children && 'border-b')}>
        <h2 id={headingId} className="text-[15px] font-semibold">
          {title}
        </h2>
        {status && <StatusLine status={status} />}
        {action && <div className="ml-auto">{action}</div>}
        {hint && <p className="basis-full text-sm text-pretty text-muted-foreground">{hint}</p>}
      </header>
      {children}
    </section>
  );
}
