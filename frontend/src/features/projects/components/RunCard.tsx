import { Link } from 'react-router-dom';
import { StageSegments } from '@/components/common/StageSegments';
import { Badge } from '@/components/ui/badge';
import { STAGE_NAMES } from '@/constants/stages';
import { RUN_COPY } from '@/features/runs/constants';
import { firstOpenStage, runStages } from '@/features/runs/lib/runStages';
import { formatDateRange } from '@/lib/dates';
import { cn } from '@/lib/utils';
import { routes } from '@/routes/paths';
import type { RunOut } from '@/types/api';
import { PROJECT_COPY } from '../constants';

interface Props {
  run: RunOut;
}

/** One run of a project: its note, window and current stage. */
export function RunCard({ run }: Props) {
  const stages = runStages(run);
  const delivered = stages.every((view) => view.state === 'done');
  const stageName = delivered ? PROJECT_COPY.delivered : STAGE_NAMES[firstOpenStage(stages)];

  return (
    <Link
      to={routes.run(run.project_id, run.run_id)}
      className={cn(
        'flex items-center gap-6 rounded-card border bg-card px-5 py-4.5 hover:border-primary',
        delivered && 'bg-muted/40 text-muted-foreground',
      )}
    >
      <span className="w-14 shrink-0 font-semibold">{RUN_COPY.runLabel(run.run_number)}</span>
      <div className="min-w-0 flex-1">
        <p className={cn('text-[15px] font-medium text-pretty wrap-anywhere', !run.note && 'text-muted-foreground')}>
          {run.note || PROJECT_COPY.noNote}
        </p>
        {run.start_date && run.target_end_date && (
          <p className="mt-0.5 text-sm text-muted-foreground">{formatDateRange(run.start_date, run.target_end_date)}</p>
        )}
      </div>
      {run.status === 'qna_waiting' && (
        <Badge className="h-auto bg-warn-soft px-2.5 py-1 text-warn-soft-foreground">{PROJECT_COPY.questionWaiting}</Badge>
      )}
      <div className="flex w-37.5 shrink-0 flex-col items-end gap-1.5">
        <StageSegments stages={stages} />
        <span className="text-sm font-medium">{stageName}</span>
      </div>
    </Link>
  );
}
