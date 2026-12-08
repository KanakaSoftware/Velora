import { useSortable } from '@dnd-kit/sortable';
import { ChevronDown, ChevronRight, GripVertical, Trash2 } from 'lucide-react';
import { TypeTag } from '@/components/common/TypeTag';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { DELIVERY_COPY, ROW_INDENT_BASE_PX, ROW_INDENT_STEP_PX } from '../constants';
import type { PlanNode } from '../lib/planTree';

const CHEVRON_STROKE_WIDTH = 2.25;

/** How a row looks while another row is dragged. */
export type DropState = 'idle' | 'valid' | 'invalid';

export interface PlanRowProps {
  node: PlanNode;
  depth: number;
  points: number;
  open: boolean;
  readOnly: boolean;
  dropState: DropState;
  /** Retry of a failed save, shown with an inline error. */
  retry?: () => void;
  onToggle: () => void;
  onDelete: () => void;
  /** Opens the item drawer. */
  onOpen: () => void;
}

function metaOf({ task, children }: PlanNode): string {
  if (task.item_type === 'epic') return DELIVERY_COPY.epicMeta(children.length);
  return DELIVERY_COPY.sectionMeta(task.spec_refs.length);
}

/** One plan tree row: handle, chevron, tag, key and title, meta, points and delete. */
export function PlanRow({ node, depth, points, open, readOnly, dropState, retry, onToggle, onDelete, onOpen }: PlanRowProps) {
  const { task } = node;
  const isEpic = task.item_type === 'epic';
  const indent = ROW_INDENT_BASE_PX + depth * ROW_INDENT_STEP_PX;
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, isDragging, isOver } = useSortable({
    id: task.id,
    disabled: readOnly,
  });

  return (
    <div
      ref={setNodeRef}
      data-testid={`plan-row-${task.item_key}`}
      className={cn(
        'border-t border-track',
        (isDragging || dropState === 'invalid') && 'opacity-45',
        isOver && dropState === 'valid' && 'shadow-[inset_0_2px_0_var(--primary)]',
      )}
    >
      <div className="group flex items-center gap-2.5 py-2 pr-3 hover:bg-hover-row" style={{ paddingLeft: indent }}>
        {!readOnly && (
          <button
            ref={setActivatorNodeRef}
            type="button"
            aria-label={DELIVERY_COPY.dragHandle(task.item_key)}
            className="-ml-1 flex size-5 cursor-grab items-center justify-center text-placeholder select-none"
            {...attributes}
            {...listeners}
          >
            <GripVertical className="size-4" />
          </button>
        )}
        <button
          type="button"
          aria-expanded={open}
          aria-label={DELIVERY_COPY.toggleRow(task.item_key)}
          className="flex size-5 items-center justify-center text-foreground/70"
          onClick={onToggle}
        >
          {open ? (
            <ChevronDown className="size-4" strokeWidth={CHEVRON_STROKE_WIDTH} />
          ) : (
            <ChevronRight className="size-4" strokeWidth={CHEVRON_STROKE_WIDTH} />
          )}
        </button>
        <TypeTag type={task.item_type} className="w-12" />
        <button
          type="button"
          data-item-key={task.item_key}
          aria-label={DELIVERY_COPY.openItem(task.item_key)}
          title={task.title}
          className="flex min-w-0 flex-1 cursor-pointer items-baseline gap-2.5 text-left"
          onClick={onOpen}
        >
          <span className="shrink-0 font-mono text-[11px] whitespace-nowrap text-muted-foreground group-hover:text-primary">
            {task.item_key}
          </span>
          <span className={cn('min-w-0 truncate group-hover:text-primary', isEpic ? 'font-semibold' : 'font-medium')}>
            {task.title}
          </span>
        </button>
        <span className="font-mono text-[11.5px] whitespace-nowrap text-muted-foreground">{metaOf(node)}</span>
        <span className="w-11 text-right font-mono text-xs">{DELIVERY_COPY.points(points)}</span>
        {!readOnly && (
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            aria-label={DELIVERY_COPY.deleteItem(task.item_key)}
            className="text-placeholder hover:bg-danger-tint hover:text-danger-text"
            onClick={onDelete}
          >
            <Trash2 aria-hidden />
          </Button>
        )}
      </div>
      {retry && (
        <ErrorBanner
          className="mx-3 mb-2"
          message={DELIVERY_COPY.saveFailed}
          action={
            <Button type="button" variant="outline" size="sm" onClick={retry}>
              {DELIVERY_COPY.retry}
            </Button>
          }
        />
      )}
    </div>
  );
}
