import { useState } from 'react';
import { Check } from 'lucide-react';
import { useInterval, useMediaQuery } from 'usehooks-ts';
import { cn } from '@/lib/utils';
import { PROGRESS_STEP_MS } from '../constants';

export type ProgressPhase = 'pending' | 'running' | 'done' | 'error';
type StepState = 'todo' | 'active' | 'done';

const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)';

interface Props {
  steps: string[];
  phase: ProgressPhase;
  /** A message shown under one step, e.g. the backend's reason for an unreadable repository. */
  problem?: { stepIndex: number; text: string };
}

/** Steps are presentational: the backend reports no progress, so they advance on a timer. */
function stepStates(count: number, phase: ProgressPhase, activeIndex: number, reducedMotion: boolean): StepState[] {
  if (phase === 'pending') return Array(count).fill('todo');
  if (phase === 'done') return Array(count).fill('done');
  const active = reducedMotion ? count - 1 : activeIndex;
  return Array.from({ length: count }, (_, index) => (index < active ? 'done' : index === active ? 'active' : 'todo'));
}

const MARK_CLASSES: Record<StepState, string> = {
  done: 'bg-primary text-primary-foreground',
  active: 'bg-card ring-2 ring-inset ring-primary',
  todo: 'bg-card ring-1 ring-inset ring-line-strong',
};

function StepMark({ state }: { state: StepState }) {
  return (
    <span className={cn('grid size-5 shrink-0 place-items-center rounded-full', MARK_CLASSES[state])}>
      {state === 'done' && <Check className="size-3" aria-hidden />}
      {state === 'active' && <span className="size-2 rounded-full bg-primary" />}
    </span>
  );
}

export function ProgressSteps({ steps, phase, problem }: Props) {
  const [activeIndex, setActiveIndex] = useState(0);
  const reducedMotion = useMediaQuery(REDUCED_MOTION_QUERY);
  const lastIndex = steps.length - 1;
  useInterval(
    () => setActiveIndex((index) => Math.min(index + 1, lastIndex)),
    phase === 'running' && !reducedMotion ? PROGRESS_STEP_MS : null,
  );
  const states = stepStates(steps.length, phase, activeIndex, reducedMotion);

  return (
    <ol className="mt-2 flex flex-col rounded-card border bg-card px-4.5 py-1.5">
      {steps.map((label, index) => (
        <li key={`${index}-${label}`} className="border-b py-2.5 last:border-b-0">
          <div className={cn('flex items-center gap-3', states[index] === 'todo' && 'text-muted-foreground')}>
            <StepMark state={states[index]} />
            <span className="min-w-0 flex-1 wrap-anywhere">{label}</span>
            <span className="sr-only">{states[index]}</span>
          </div>
          {problem?.stepIndex === index && <p className="mt-1.5 pl-8 text-sm wrap-anywhere text-danger-text">{problem.text}</p>}
        </li>
      ))}
    </ol>
  );
}
