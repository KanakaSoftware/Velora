import { cn } from '@/lib/utils';
import type { RunStage, StageState } from '@/types/api';

interface Props {
  stages: { stage: RunStage; state: StageState }[];
}

// A waiting stage has been reached, so it shows as primary.
const SEGMENT_CLASSES: Record<StageState, string> = {
  done: 'bg-primary',
  waiting: 'bg-primary',
  current: 'bg-stage-current',
  todo: 'bg-border',
};

/** Four short bars for a run's stages. A delivered run (every stage done) recedes to grey. */
export function StageSegments({ stages }: Props) {
  const delivered = stages.every((view) => view.state === 'done');
  return (
    <span className="flex gap-1" aria-hidden="true">
      {stages.map((view) => (
        <span
          key={view.stage}
          data-state={view.state}
          className={cn('h-1.5 w-5.5 rounded-full', delivered ? 'bg-stage-delivered' : SEGMENT_CLASSES[view.state])}
        />
      ))}
    </span>
  );
}
