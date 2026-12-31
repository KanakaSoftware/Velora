import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { ErrorEntryBanner } from '@/features/runs/components/ErrorEntryBanner';
import { START_COPY } from '../constants';
import type { StartState } from '../hooks/useStartProject';

interface Props {
  state: StartState;
  questionsPath: string | null;
  specsPath: string | null;
  /** Whether the 422 detail is already shown on the repository step. */
  detailOnStep: boolean;
  onRetry: () => void;
  onEditSources: () => void;
}

function ResultCard({ title, hint, action }: { title: string; hint?: string; action: ReactNode }) {
  return (
    <div className="mt-3.5 flex items-center gap-3.5 rounded-card border-[1.5px] border-primary bg-card px-4.5 py-4">
      <div className="flex-1">
        <p className="font-semibold">{title}</p>
        {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      </div>
      {action}
    </div>
  );
}

/** What "Getting it ready" ended with. */
export function StartResult({ state, questionsPath, specsPath, detailOnStep, onRetry, onEditSources }: Props) {
  const copy = START_COPY.result;

  if (state.phase === 'done' && state.destination === 'questions' && questionsPath) {
    return (
      <ResultCard
        title={copy.questionReady}
        hint={copy.questionReadyHint}
        action={
          <Button asChild size="lg">
            <Link to={questionsPath}>{copy.startAnswering}</Link>
          </Button>
        }
      />
    );
  }
  if (state.phase === 'done' && specsPath) {
    return (
      <ResultCard
        title={copy.specsReady}
        action={
          <Button asChild size="lg">
            <Link to={specsPath}>{copy.goToSpecs}</Link>
          </Button>
        }
      />
    );
  }
  if (state.phase === 'unreadable' || state.phase === 'filesRefused') {
    const editSources = (
      <Button type="button" variant="outline" onClick={onEditSources}>
        {copy.editSources}
      </Button>
    );
    return detailOnStep ? (
      <div className="mt-3.5">{editSources}</div>
    ) : (
      <ErrorBanner className="mt-3.5" message={state.detail} action={editSources} />
    );
  }
  if (state.phase === 'runFailed') return <ErrorEntryBanner className="mt-3.5" entry={state.error} />;
  if (state.phase === 'failed' || state.phase === 'blocked') {
    return (
      <ErrorBanner
        className="mt-3.5"
        message={state.phase === 'blocked' ? state.detail : copy.failed}
        action={
          <Button type="button" variant="outline" onClick={onRetry}>
            {copy.retry}
          </Button>
        }
      />
    );
  }
  return null;
}
