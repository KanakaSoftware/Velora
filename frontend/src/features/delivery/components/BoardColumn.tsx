import { useDroppable } from '@dnd-kit/core';
import { cn } from '@/lib/utils';
import type { BoardStatus } from '@/types/api';
import { BOARD_COLUMN_LABELS, BOARD_COLUMN_MIN_HEIGHT, DELIVERY_COPY } from '../constants';
import type { BoardCard } from '../lib/board';
import { BoardCardView } from './BoardCardView';

interface Props {
  status: BoardStatus;
  cards: BoardCard[];
  onOpen: (itemKey: string) => void;
}

/** One status column: name, card count and total points, then its cards. A drop target for cards. */
export function BoardColumn({ status, cards, onOpen }: Props) {
  const { setNodeRef, isOver } = useDroppable({ id: status });
  const points = cards.reduce((total, card) => total + card.points, 0);
  const name = BOARD_COLUMN_LABELS[status];
  return (
    <section
      ref={setNodeRef}
      aria-label={name}
      className={cn('rounded-card bg-surface-sunken p-2.5', isOver && 'ring-2 ring-primary')}
      style={{ minHeight: BOARD_COLUMN_MIN_HEIGHT }}
    >
      <header className="flex items-baseline gap-2 px-1 pt-0.5 pb-2.5">
        <h2 className="text-[13px] font-semibold">{name}</h2>
        <span className="font-mono text-[11.5px] text-muted-foreground">{cards.length}</span>
        <span className="flex-1" />
        <span className="font-mono text-[11.5px] text-muted-foreground">{DELIVERY_COPY.points(points)}</span>
      </header>
      <div className="flex flex-col gap-2">
        {cards.map((card) => (
          <BoardCardView key={card.task.id} card={card} onOpen={() => onOpen(card.task.item_key)} />
        ))}
      </div>
    </section>
  );
}
