import { cn } from '@/lib/utils';
import type { PlanLevel } from '@/types/api';

const TYPE_TAGS: Record<PlanLevel, { label: string; classes: string }> = {
  epic: { label: 'EPIC', classes: 'bg-foreground text-primary-foreground' },
  story: { label: 'STORY', classes: 'bg-primary-soft text-primary-soft-foreground' },
  task: { label: 'TASK', classes: 'bg-secondary text-tag-task-foreground' },
  subtask: { label: 'SUB-TASK', classes: 'bg-card text-tag-task-foreground ring-1 ring-line-strong ring-inset' },
};

interface Props {
  type: PlanLevel;
  className?: string;
}

/** The mono `EPIC` / `STORY` / `TASK` / `SUB-TASK` tag of a work item. */
export function TypeTag({ type, className }: Props) {
  const { label, classes } = TYPE_TAGS[type];
  return (
    <span
      className={cn(
        'inline-block shrink-0 rounded-tag px-1.5 py-px text-center font-mono text-[10px] font-medium tracking-wider',
        classes,
        className,
      )}
    >
      {label}
    </span>
  );
}
