import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import type { RunRequirement } from '@/features/settings/lib/runRequirements';
import { DELIVERY_COPY } from '../constants';

interface Props {
  count: number;
  points: number;
  /** Both actions wait while items are generated. */
  busy: boolean;
  /** Regenerate waits for the settings a run needs; its reason replaces the hint. */
  runBlock: RunRequirement;
  /** The list is saved: Create reads `Created` and does nothing. */
  created: boolean;
  creating: boolean;
  onRegenerate: () => void;
  onCreate: () => void;
}

/** `{n} proposed · {total} pt`, Regenerate and Create. */
export function PlanSummaryBar({ count, points, busy, runBlock, created, creating, onRegenerate, onCreate }: Props) {
  const regenerateButton = (
    <Button type="button" variant="outline" disabled={busy || runBlock.blocked} onClick={onRegenerate}>
      {DELIVERY_COPY.regenerate}
    </Button>
  );

  return (
    <div className="mt-6 flex flex-wrap items-center gap-3.5 rounded-card border bg-card px-4.5 py-3.5 shadow-card">
      <span className="font-semibold">{DELIVERY_COPY.proposed(count)}</span>
      <span aria-hidden className="size-1 rounded-full bg-line-strong" />
      <span className="font-mono text-[12.5px] text-muted-foreground">{DELIVERY_COPY.points(points)}</span>
      <span className="flex-1" />
      {runBlock.blocked ? (
        <WithReason reason={runBlock.reason}>{regenerateButton}</WithReason>
      ) : (
        <Tooltip>
          <TooltipTrigger asChild>{regenerateButton}</TooltipTrigger>
          <TooltipContent>{DELIVERY_COPY.regenerateHint}</TooltipContent>
        </Tooltip>
      )}
      <Button type="button" disabled={busy || created || creating || count === 0} onClick={onCreate}>
        {created ? DELIVERY_COPY.created : DELIVERY_COPY.create(count)}
      </Button>
    </div>
  );
}
