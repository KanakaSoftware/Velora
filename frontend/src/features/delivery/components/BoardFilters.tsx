import { Toggle } from '@/components/ui/toggle';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { cn } from '@/lib/utils';
import type { TaskOut } from '@/types/api';
import { ALL_EPICS, DELIVERY_COPY } from '../constants';

const PILL = 'h-auto rounded-full px-3 py-1.25 text-[13px] font-medium';

interface Props {
  epics: TaskOut[];
  /** `item_key` of the selected epic, or `null` for all. */
  epicKey: string | null;
  /** Shows the Spec changed toggle. */
  specsChanged: boolean;
  changedOnly: boolean;
  onEpicChange: (epicKey: string | null) => void;
  onChangedOnlyChange: (changedOnly: boolean) => void;
}

/** Epic pills and the Spec changed toggle. */
export function BoardFilters({ epics, epicKey, specsChanged, changedOnly, onEpicChange, onChangedOnlyChange }: Props) {
  const pills = [
    { key: ALL_EPICS, label: DELIVERY_COPY.allEpics },
    ...epics.map((epic) => ({ key: epic.item_key, label: epic.title })),
  ];
  return (
    <div className="mt-5 flex flex-wrap items-center gap-1.5">
      <ToggleGroup
        type="single"
        className="flex-wrap"
        value={epicKey ?? ALL_EPICS}
        // A click on the selected pill would clear the value; the selection stays.
        onValueChange={(value) => value && onEpicChange(value === ALL_EPICS ? null : value)}
      >
        {pills.map(({ key, label }) => (
          <ToggleGroupItem
            key={key}
            value={key}
            className={cn(PILL, 'bg-secondary data-[state=on]:bg-foreground data-[state=on]:text-primary-foreground')}
          >
            {label}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <span className="flex-1" />
      {specsChanged && (
        <Toggle
          pressed={changedOnly}
          onPressedChange={onChangedOnlyChange}
          className={cn(
            PILL,
            'gap-1.5 border bg-card data-[state=on]:border-warn data-[state=on]:bg-warn-soft data-[state=on]:text-warn-soft-foreground',
          )}
        >
          <span aria-hidden className="size-1.75 rounded-full bg-warn" />
          {DELIVERY_COPY.specChanged}
        </Toggle>
      )}
    </div>
  );
}
