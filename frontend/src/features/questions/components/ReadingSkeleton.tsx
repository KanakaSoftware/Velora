import { Skeleton } from '@/components/ui/skeleton';
import { QUESTIONS_COPY } from '../constants';

/** Stands in for the next question while the backend reads an answer. */
export function ReadingSkeleton() {
  return (
    <div className="mt-7 rounded-card border bg-card p-6 shadow-card" aria-busy>
      <p className="text-sm font-medium text-muted-foreground">{QUESTIONS_COPY.reading}</p>
      <Skeleton className="mt-3.5 h-5 w-3/4" />
      <Skeleton className="mt-2.5 h-27.5 w-full" />
    </div>
  );
}
