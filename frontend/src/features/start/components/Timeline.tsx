import { DatePicker } from '@/components/common/DatePicker';
import { formatDateRange } from '@/lib/dates';
import { cn } from '@/lib/utils';
import { HOURS_PER_POINT_COPY, START_COPY } from '../constants';
import { HoursPerPointField } from './HoursPerPointField';

/** A run's dates as ISO strings, and its hours per point as typed; the end is `null` until the user picks it. */
export interface TimelineRange {
  start: string;
  end: string | null;
  hoursPerPoint: string;
}

interface Props {
  range: TimelineRange;
  /** Not needed when `readOnly`. */
  onChange?: (range: TimelineRange) => void;
  /** Once the first message is sent the dates and point value can't change. */
  readOnly?: boolean;
  className?: string;
}

/**
 * The run's dates and point value: two always-open rows on the form, then
 * `Timeline {range} · {h} hours per story point` once the first message is sent.
 */
export function Timeline({ range, onChange, readOnly = false, className }: Props) {
  const { start, end, hoursPerPoint } = range;
  const copy = START_COPY.timeline;

  if (readOnly) {
    return (
      <div className={cn('flex flex-wrap items-center gap-1.5 text-sm text-muted-foreground', className)}>
        <span>{copy.label}</span>
        {end !== null && (
          <span className="font-mono text-xs text-ink-soft">
            {formatDateRange(start, end)} · {HOURS_PER_POINT_COPY.summary(hoursPerPoint.trim())}
          </span>
        )}
      </div>
    );
  }

  // Labels in one column so the dates and the hours line up as one block.
  return (
    <div className={cn('grid grid-cols-[auto_1fr] items-start gap-x-3 gap-y-2 text-sm text-muted-foreground', className)}>
      <span className="leading-7">{copy.label}</span>
      <div className="flex flex-wrap items-center gap-1.5">
        <DatePicker label={copy.start} value={start} max={end ?? undefined} onChange={(next) => onChange?.({ ...range, start: next })} />
        <span aria-hidden>–</span>
        <DatePicker
          label={copy.end}
          value={end}
          placeholder={copy.pickEnd}
          min={start}
          onChange={(next) => onChange?.({ ...range, end: next })}
        />
      </div>
      <span className="leading-7">{HOURS_PER_POINT_COPY.rowLabel}</span>
      <HoursPerPointField
        label={null}
        value={hoursPerPoint}
        onChange={(next) => onChange?.({ ...range, hoursPerPoint: next })}
      />
    </div>
  );
}
