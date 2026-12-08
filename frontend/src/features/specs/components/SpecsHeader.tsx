import type { ReactNode } from 'react';
import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { SPECS_COPY } from '../constants';

interface Props {
  subtitle: string | null;
  download: ReactNode;
  showRequestChanges: boolean;
  /** Why Request changes is disabled, as its tooltip; `null` when it isn't. */
  requestChangesBlockedReason: string | null;
  onRequestChanges: () => void;
  /** Disabled during a feedback round, spec generation or after a failure. */
  canContinue: boolean;
  /** Tooltip on a disabled Continue to Delivery. */
  continueHint?: string;
  starting: boolean;
  onContinue: () => void;
}

/** Specs title, Generated time and the page actions. */
export function SpecsHeader({
  subtitle,
  download,
  showRequestChanges,
  requestChangesBlockedReason,
  onRequestChanges,
  canContinue,
  continueHint,
  starting,
  onContinue,
}: Props) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="min-w-70 flex-1">
        <h1 className="text-3xl font-semibold tracking-tight">{SPECS_COPY.title}</h1>
        {subtitle && <p className="mt-1 text-muted-foreground">{subtitle}</p>}
      </div>
      {download}
      {showRequestChanges && (
        <WithReason reason={requestChangesBlockedReason}>
          <Button
            type="button"
            variant="outline"
            size="lg"
            disabled={requestChangesBlockedReason !== null}
            onClick={onRequestChanges}
          >
            {SPECS_COPY.requestChanges}
          </Button>
        </WithReason>
      )}
      <WithReason reason={canContinue ? null : (continueHint ?? null)}>
        <Button type="button" size="lg" disabled={!canContinue || starting} onClick={onContinue}>
          {starting ? SPECS_COPY.starting : SPECS_COPY.continueToDelivery}
        </Button>
      </WithReason>
    </div>
  );
}
