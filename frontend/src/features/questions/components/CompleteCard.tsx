import { Check } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { QUESTIONS_COPY } from '../constants';

/** Shown when Pick my Brain has no more questions. */
export function CompleteCard({ specsPath }: { specsPath: string }) {
  return (
    <div className="mt-7 flex items-center gap-4 rounded-card border bg-card px-6 py-5.5">
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-primary-wash font-semibold text-primary-soft-foreground">
        <Check aria-hidden className="size-4" />
      </span>
      <div className="flex-1">
        <p className="font-semibold">{QUESTIONS_COPY.completeTitle}</p>
        <p className="text-sm text-muted-foreground">{QUESTIONS_COPY.completeHint}</p>
      </div>
      <Button asChild size="lg">
        <Link to={specsPath}>{QUESTIONS_COPY.continueToSpecs}</Link>
      </Button>
    </div>
  );
}
