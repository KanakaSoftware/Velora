import { DndContext } from '@dnd-kit/core';
import { render, screen } from '@testing-library/react';
import { TooltipProvider } from '@/components/ui/tooltip';
import { exampleTasks } from '@/test/tasks';
import { DELIVERY_COPY } from '../constants';
import { boardCards } from '../lib/board';
import { BoardCardView } from './BoardCardView';

function renderCard(stale: boolean) {
  const tasks = exampleTasks().map((task) =>
    task.id === 'US-01' ? { ...task, stale, spec_refs: ['specification#Flow', 'lld#Data model'] } : task,
  );
  const card = boardCards(tasks).find(({ task }) => task.id === 'US-01')!;
  render(
    <DndContext>
      <TooltipProvider>
        <BoardCardView card={card} onOpen={() => {}} />
      </TooltipProvider>
    </DndContext>,
  );
  return screen.getByTestId('board-card-US-01');
}

describe('BoardCardView', () => {
  it('shows the key, the epic, the sections chip and the rolled-up points', () => {
    const card = renderCard(false);

    expect(card).toHaveTextContent('US-01');
    expect(card).toHaveTextContent('EP-01');
    expect(screen.getByTestId('sections-chip')).toHaveTextContent('2');
    expect(card).toHaveTextContent(DELIVERY_COPY.points(5));
  });

  it('marks a stale card with the dot, its text and the warn border', () => {
    const card = renderCard(true);

    expect(screen.getByTestId('stale-dot')).toBeInTheDocument();
    expect(card).toHaveTextContent(DELIVERY_COPY.staleCard);
    expect(card).toHaveClass('border-warn');
  });

  it('has no stale dot otherwise', () => {
    const card = renderCard(false);

    expect(screen.queryByTestId('stale-dot')).not.toBeInTheDocument();
    expect(card).not.toHaveClass('border-warn');
  });
});
