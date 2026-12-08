import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { cn } from '@/lib/utils';
import { BOARD_STATUSES, type BoardStatus } from '@/types/api';
import { BOARD_COLUMN_LABELS } from '../constants';

interface Props {
  status: BoardStatus;
  label: string;
  compact?: boolean;
  onChange: (status: BoardStatus) => void;
}

function isBoardStatus(value: string): value is BoardStatus {
  return BOARD_STATUSES.some((status) => status === value);
}

/** A work item's status, one of the five board columns. */
export function StatusSelect({ status, label, compact = false, onChange }: Props) {
  return (
    <Select value={status} onValueChange={(value) => isBoardStatus(value) && onChange(value)}>
      <SelectTrigger aria-label={label} size={compact ? 'sm' : 'default'} className={cn(compact && 'text-xs')}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {BOARD_STATUSES.map((value) => (
          <SelectItem key={value} value={value}>
            {BOARD_COLUMN_LABELS[value]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
