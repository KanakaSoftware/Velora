import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Calendar } from '@/components/ui/calendar';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { formatDate, fromIsoDate, toIsoDate } from '@/lib/dates';

interface Props {
  /** ISO date; `null` shows `placeholder`. */
  value: string | null;
  onChange: (iso: string) => void;
  label: string;
  placeholder?: string;
  /** ISO dates outside this range can't be picked. */
  min?: string;
  max?: string;
  disabled?: boolean;
}

/** A date button that opens a calendar. Dates travel as ISO strings. */
export function DatePicker({ value, onChange, label, placeholder, min, max, disabled }: Props) {
  const [open, setOpen] = useState(false);
  const selected = value === null ? undefined : fromIsoDate(value);
  const shown = value === null ? placeholder : formatDate(value);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-label={`${label}: ${shown}`}
          className="font-mono"
          disabled={disabled}
        >
          {shown}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          selected={selected}
          defaultMonth={selected ?? (min ? fromIsoDate(min) : undefined)}
          disabled={[...(min ? [{ before: fromIsoDate(min) }] : []), ...(max ? [{ after: fromIsoDate(max) }] : [])]}
          onSelect={(date) => {
            if (!date) return;
            onChange(toIsoDate(date));
            setOpen(false);
          }}
        />
      </PopoverContent>
    </Popover>
  );
}
