import { useId, useState, type ReactNode } from 'react';
import { Input } from '@/components/ui/input';
import { HOURS_PER_POINT_COPY } from '../constants';
import { hoursPerPointError } from '../lib/hoursPerPoint';

interface Props {
  /** As typed, so a half-typed value isn't lost. */
  value: string;
  onChange: (value: string) => void;
  /**
   * Visible text before the input, or `null` when the caller labels the row itself (the Timeline's label
   * column). The input's accessible name stays `HOURS_PER_POINT_COPY.name`.
   */
  label?: string | null;
  disabled?: boolean;
  /** Shown at the end of the row, e.g. the Timeline's Done. */
  trailing?: ReactNode;
  className?: string;
}

/**
 * "One story point is [8] hours", sized like the date pickers next to it. The error shows once the
 * user leaves the field, so it doesn't flash while typing, then follows every change.
 */
export function HoursPerPointField({
  value,
  onChange,
  label = HOURS_PER_POINT_COPY.label,
  disabled = false,
  trailing,
  className,
}: Props) {
  const id = useId();
  const errorId = `${id}-error`;
  const [touched, setTouched] = useState(false);
  const error = touched ? hoursPerPointError(value) : null;

  return (
    <div className={className}>
      <div className="flex items-center gap-1.5 text-sm text-muted-foreground">
        {label && <label htmlFor={id}>{label}</label>}
        <Input
          id={id}
          inputMode="decimal"
          aria-label={HOURS_PER_POINT_COPY.name}
          className="h-7 w-12 px-2 text-center font-mono text-[0.8rem] text-foreground md:text-[0.8rem]"
          value={value}
          aria-invalid={error !== null}
          aria-describedby={error ? errorId : undefined}
          disabled={disabled}
          onBlur={() => setTouched(true)}
          onChange={(event) => onChange(event.target.value)}
        />
        <span>{HOURS_PER_POINT_COPY.unit}</span>
        {trailing}
      </div>
      {error && (
        <p id={errorId} className="mt-1.5 text-xs text-danger-text">
          {error}
        </p>
      )}
    </div>
  );
}
