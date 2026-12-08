import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { SETUP_COPY } from '../constants';

interface Props {
  /** A `created` run has nothing to save: its note and dates go with the first message. */
  canSave: boolean;
  dirty: boolean;
  /** Why Save is disabled, shown as its tooltip; `null` when it isn't. */
  saveBlockedReason: string | null;
  /** Why Continue is disabled, shown as its tooltip; `null` when it isn't. */
  continueBlockedReason: string | null;
  saving: boolean;
  showSaved: boolean;
  starting: boolean;
  canContinue: boolean;
  onSave: () => void;
  onContinue: () => void;
}

/** Save changes and Continue. */
export function SetupFooter({
  canSave,
  dirty,
  saveBlockedReason,
  continueBlockedReason,
  saving,
  showSaved,
  starting,
  canContinue,
  onSave,
  onContinue,
}: Props) {
  return (
    <div className="mt-8 flex items-center justify-end gap-3">
      {showSaved && !dirty && <span className="text-sm text-muted-foreground">{SETUP_COPY.saved}</span>}
      {canSave && (
        <WithReason reason={saveBlockedReason}>
          <Button
            type="button"
            variant="outline"
            size="lg"
            disabled={saveBlockedReason !== null || !dirty || saving}
            onClick={onSave}
          >
            {saving ? SETUP_COPY.saving : SETUP_COPY.save}
          </Button>
        </WithReason>
      )}
      <WithReason reason={continueBlockedReason}>
        <Button type="button" size="lg" disabled={continueBlockedReason !== null || !canContinue || starting} onClick={onContinue}>
          {starting ? SETUP_COPY.starting : SETUP_COPY.continue}
        </Button>
      </WithReason>
    </div>
  );
}
