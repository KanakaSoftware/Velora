import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';
import type { ProjectStatus } from '@/types/api';

const STATUS_CHIPS: Record<ProjectStatus, { label: string; classes: string }> = {
  draft: { label: 'Draft', classes: 'bg-muted text-muted-foreground' },
  clarifying: { label: 'Clarifying', classes: 'bg-warn-soft text-warn-soft-foreground' },
  in_progress: { label: 'In progress', classes: 'bg-primary-tint text-primary-soft-foreground' },
  ready: { label: 'Ready', classes: 'bg-primary-soft text-primary-soft-foreground' },
};

interface Props {
  status: ProjectStatus;
  className?: string;
}

/** A project's status as a pill. */
export function StatusChip({ status, className }: Props) {
  const { label, classes } = STATUS_CHIPS[status];
  return <Badge className={cn('h-auto px-2 py-0.5', classes, className)}>{label}</Badge>;
}
