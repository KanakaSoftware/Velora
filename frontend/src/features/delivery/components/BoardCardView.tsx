import { useDraggable } from '@dnd-kit/core';
import { FileText } from 'lucide-react';
import { TypeTag } from '@/components/common/TypeTag';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import { DELIVERY_COPY } from '../constants';
import type { BoardCard } from '../lib/board';

interface Props {
  card: BoardCard;
  onOpen: () => void;
}

const CARD_CLASS = 'w-full rounded-nav border bg-card px-3 py-2.5 text-left shadow-card';

/** The card's content: key, stale dot, type, title, epic, spec-section count and points. */
function BoardCardBody({ card: { task, epic, points } }: { card: BoardCard }) {
  const sections = task.spec_refs.length;
  return (
    <>
      <div className="flex items-center gap-1.5">
        <span className="font-mono text-[11px] text-muted-foreground">{task.item_key}</span>
        {task.stale && (
          <Tooltip>
            <TooltipTrigger asChild>
              <span data-testid="stale-dot" className="size-1.75 rounded-full bg-warn" />
            </TooltipTrigger>
            <TooltipContent>{DELIVERY_COPY.staleCard}</TooltipContent>
          </Tooltip>
        )}
        {task.stale && <span className="sr-only">{DELIVERY_COPY.staleCard}</span>}
        <span className="flex-1" />
        <TypeTag type={task.item_type} />
      </div>
      <div className="mt-1.5 text-[13px] leading-snug font-medium wrap-anywhere">{task.title}</div>
      <div className="mt-0.5 text-[11.5px] wrap-anywhere text-muted-foreground">{epic.title}</div>
      <div className="mt-2.5 flex items-center gap-1.5">
        <Tooltip>
          <TooltipTrigger asChild>
            <span
              data-testid="sections-chip"
              className="inline-flex items-center gap-1 rounded-tag bg-primary-tint px-1.5 py-px font-mono text-[11px] text-primary-soft-foreground"
            >
              <FileText aria-hidden className="size-3" />
              {sections}
            </span>
          </TooltipTrigger>
          <TooltipContent>{DELIVERY_COPY.implements(sections)}</TooltipContent>
        </Tooltip>
        <span className="flex-1" />
        <span className="font-mono text-[11px] text-muted-foreground">{DELIVERY_COPY.points(points)}</span>
      </div>
    </>
  );
}

/** A board card. Opens the drawer on click and drags to another column. */
export function BoardCardView({ card, onOpen }: Props) {
  const { task } = card;
  const { setNodeRef, listeners, isDragging } = useDraggable({ id: task.id });
  return (
    <button
      ref={setNodeRef}
      type="button"
      data-item-key={task.item_key}
      data-testid={`board-card-${task.item_key}`}
      className={cn(CARD_CLASS, 'hover:border-primary', task.stale && 'border-warn', isDragging && 'opacity-40')}
      onClick={onOpen}
      {...listeners}
    >
      <BoardCardBody card={card} />
    </button>
  );
}

/** The copy of a card that follows the pointer while it's dragged. */
export function BoardCardOverlay({ card }: { card: BoardCard }) {
  return (
    <div className={cn(CARD_CLASS, 'cursor-grabbing border-primary')}>
      <BoardCardBody card={card} />
    </div>
  );
}
