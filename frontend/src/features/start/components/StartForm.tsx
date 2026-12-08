import { ArrowLeft } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { toIsoDate } from '@/lib/dates';
import { DEFAULT_HOURS_PER_POINT, PROJECT_NAME_MAX_LENGTH, START_COPY } from '../constants';
import { hoursPerPointError } from '../lib/hoursPerPoint';
import { PromptPreview } from './PromptPreview';
import { Timeline, type TimelineRange } from './Timeline';

export interface StartDetails {
  name: string;
  timeline: TimelineRange & { end: string };
}

interface Props {
  /** New run: the project exists, so this fixed title replaces the name field. */
  fixedTitle?: string;
  /** The description, or `''` when starting from files only. */
  text: string;
  onBack: () => void;
  onStart: (details: StartDetails) => void;
}

/** Why **Start the run** is disabled, shown as its tooltip; `null` when it isn't. */
function startBlockedReason(nameMissing: boolean, endMissing: boolean, hoursPerPoint: string): string | null {
  if (nameMissing) return START_COPY.nameFirst;
  if (endMissing) return START_COPY.pickEndFirst;
  return hoursPerPointError(hoursPerPoint);
}

/** Name the project (unless it exists) and pick the run's dates and point value; **Start the run** needs them all. */
export function StartForm({ fixedTitle, text, onBack, onStart }: Props) {
  const [name, setName] = useState('');
  const [timeline, setTimeline] = useState<TimelineRange>(() => ({
    start: toIsoDate(new Date()),
    end: null,
    hoursPerPoint: String(DEFAULT_HOURS_PER_POINT),
  }));
  const trimmed = name.trim();
  const end = timeline.end;
  const blockedReason = startBlockedReason(fixedTitle === undefined && trimmed === '', end === null, timeline.hoursPerPoint);
  const canStart = blockedReason === null;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canStart || end === null) return;
    onStart({ name: trimmed, timeline: { ...timeline, end } });
  }

  return (
    <form onSubmit={handleSubmit}>
      <Button type="button" variant="link" className="-ml-2 text-muted-foreground" onClick={onBack}>
        <ArrowLeft aria-hidden />
        {START_COPY.back}
      </Button>
      {fixedTitle === undefined ? (
        <Input
          autoFocus
          value={name}
          maxLength={PROJECT_NAME_MAX_LENGTH}
          placeholder={START_COPY.namePlaceholder}
          aria-label={START_COPY.namePlaceholder}
          onChange={(event) => setName(event.target.value)}
          className="mt-3.5 h-11.5 px-2 text-3xl font-semibold tracking-tight md:text-3xl"
        />
      ) : (
        <h1 className="mt-3.5 truncate text-3xl font-semibold tracking-tight" title={fixedTitle}>
          {fixedTitle}
        </h1>
      )}
      <PromptPreview text={text} />
      <Timeline className="mt-5.5" range={timeline} onChange={setTimeline} />
      <div className="mt-6 flex justify-end">
        <WithReason reason={blockedReason}>
          <Button type="submit" size="lg" disabled={!canStart}>
            {START_COPY.startRun}
          </Button>
        </WithReason>
      </div>
    </form>
  );
}
