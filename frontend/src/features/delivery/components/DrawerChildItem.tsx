import { ChevronRight } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { BoardStatus, TaskOut } from '@/types/api';
import { DELIVERY_COPY } from '../constants';
import type { PlanNode } from '../lib/planTree';
import { StatusSelect } from './StatusSelect';

interface Props {
  node: PlanNode;
  nested: boolean;
  /** Rolled-up points by item id. */
  points: ReadonlyMap<string, number>;
  onOpenItem: (itemKey: string) => void;
  onStatusChange?: (task: TaskOut, status: BoardStatus) => void;
}

/** One task or sub-task row in the drawer's list, with its own sub-tasks nested below. */
export function DrawerChildItem({ node, nested, points, onOpenItem, onStatusChange }: Props) {
  const { task: child, children } = node;
  return (
    <li>
      <div
        className={cn(
          'group flex items-center gap-2 rounded-control border border-track bg-card px-2.5 text-[13px] transition-colors',
          'hover:border-primary hover:bg-hover-row',
          nested ? 'py-1' : 'py-1.5',
        )}
      >
        <button
          type="button"
          aria-label={DELIVERY_COPY.openItem(child.item_key)}
          title={child.title}
          className="flex min-w-0 flex-1 items-center gap-2 self-stretch text-left"
          onClick={() => onOpenItem(child.item_key)}
        >
          <span className="shrink-0 font-mono text-[11px] text-muted-foreground">{child.item_key}</span>
          <span className="min-w-0 flex-1 truncate group-hover:text-primary">{child.title}</span>
          <ChevronRight aria-hidden className="size-4 shrink-0 text-placeholder group-hover:text-primary" />
        </button>
        <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
          {DELIVERY_COPY.points(points.get(child.id) ?? 0)}
        </span>
        {onStatusChange && child.status && (
          <StatusSelect
            compact
            status={child.status}
            label={`${DELIVERY_COPY.status} ${child.item_key}`}
            onChange={(status) => onStatusChange(child, status)}
          />
        )}
      </div>
      {children.length > 0 && (
        <ul className="mt-1.5 ml-5 flex flex-col gap-1.5">
          {children.map((grandchild) => (
            <DrawerChildItem
              key={grandchild.task.id}
              node={grandchild}
              nested
              points={points}
              onOpenItem={onOpenItem}
              onStatusChange={onStatusChange}
            />
          ))}
        </ul>
      )}
    </li>
  );
}
