import { Check } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { STAGE_NAMES, STEPPER_COPY } from '@/constants/stages';
import { STEPPER_MAX_WIDTH } from '@/constants/layout';
import { cn } from '@/lib/utils';
import type { RunStage, StageState } from '@/types/api';

export interface StepperStage {
  stage: RunStage;
  state: StageState;
  meta: string;
  failed: boolean;
  /** Tooltip of a locked column, or `null` when it can be opened. */
  lockReason: string | null;
  to: string;
}

interface Props {
  stages: StepperStage[];
  /** The stage whose page is open, if any. */
  activeStage?: RunStage;
}

const DOT_CLASSES: Record<StageState, string> = {
  done: 'bg-primary text-primary-foreground',
  waiting: 'bg-warn text-primary-foreground',
  current: 'bg-card text-primary ring-2 ring-inset ring-primary',
  todo: 'bg-card text-muted-foreground ring-1 ring-inset ring-line-strong',
};

const CONNECTOR_CLASSES: Record<StageState, string> = {
  done: 'bg-primary',
  waiting: 'bg-warn',
  current: 'bg-border',
  todo: 'bg-border',
};

const COLUMN_CLASSES = 'flex flex-col border-b-2 border-transparent pb-3 outline-none focus-visible:ring-2 focus-visible:ring-ring/50';

function StepContent({ view, index, isLast, isActive }: { view: StepperStage; index: number; isLast: boolean; isActive: boolean }) {
  return (
    <>
      <span className="flex items-center">
        <span
          className={cn('grid size-6.5 shrink-0 place-items-center rounded-full font-mono text-xs font-medium', DOT_CLASSES[view.state])}
        >
          {view.state === 'done' ? <Check className="size-3.5" aria-label={STEPPER_COPY.done} /> : index + 1}
        </span>
        {!isLast && <span className={cn('h-0.5 flex-1', CONNECTOR_CLASSES[view.state])} />}
      </span>
      <span className={cn('mt-2 truncate pr-4 text-sm', isActive ? 'font-semibold' : 'font-medium')}>
        {STAGE_NAMES[view.stage]}
      </span>
      <span className={cn('truncate pr-4 text-xs', view.failed ? 'text-danger-text' : 'text-muted-foreground')}>
        {view.meta}
      </span>
    </>
  );
}

/** Four-column run stepper. Locked columns are dimmed, keep their tooltip and can't be opened. */
export function RunStepper({ stages, activeStage }: Props) {
  return (
    <ol className="mx-auto grid grid-cols-4" style={{ maxWidth: STEPPER_MAX_WIDTH }}>
      {stages.map((view, index) => {
        const isActive = view.stage === activeStage;
        const content = <StepContent view={view} index={index} isLast={index === stages.length - 1} isActive={isActive} />;
        return (
          <li key={view.stage} className="min-w-0">
            {view.lockReason ? (
              <Tooltip>
                <TooltipTrigger asChild>
                  <span aria-disabled="true" tabIndex={0} className={cn(COLUMN_CLASSES, 'cursor-not-allowed opacity-45')}>
                    {content}
                  </span>
                </TooltipTrigger>
                <TooltipContent>{view.lockReason}</TooltipContent>
              </Tooltip>
            ) : (
              <Link
                to={view.to}
                aria-current={isActive ? 'page' : undefined}
                className={cn(COLUMN_CLASSES, 'hover:bg-hover-row', isActive && 'border-primary bg-selected')}
              >
                {content}
              </Link>
            )}
          </li>
        );
      })}
    </ol>
  );
}
