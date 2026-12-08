import { LoaderCircle } from 'lucide-react';
import { cn } from '@/lib/utils';

/** A spinner with the work in progress, announced politely to screen readers. */
export function BusyLabel({ label, className }: { label: string; className?: string }) {
  return (
    <span role="status" className={cn('inline-flex items-center gap-2 text-muted-foreground', className)}>
      <LoaderCircle aria-hidden className="size-4 shrink-0 animate-spin" />
      {label}
    </span>
  );
}
