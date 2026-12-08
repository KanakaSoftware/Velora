import { DndContext } from '@dnd-kit/core';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { exampleTasks } from '@/test/tasks';
import { DELIVERY_COPY } from '../constants';
import { buildPlanTree, findNode } from '../lib/planTree';
import { PlanRow } from './PlanRow';

const roots = buildPlanTree(exampleTasks());

function renderRow(id: string, readOnly = false) {
  const onToggle = vi.fn();
  const onOpen = vi.fn();
  render(
    <DndContext>
      <PlanRow
        node={findNode(roots, id)!}
        depth={1}
        points={5}
        open={false}
        readOnly={readOnly}
        dropState="idle"
        onToggle={onToggle}
        onDelete={() => {}}
        onOpen={onOpen}
      />
    </DndContext>,
  );
  return { user: userEvent.setup(), onToggle, onOpen };
}

describe('PlanRow', () => {
  it('opens the drawer when the key or title is clicked', async () => {
    const { user, onOpen, onToggle } = renderRow('US-02');

    // The sample task's title is its key, so the row shows "US-02" twice: the key, then the title.
    const [key, title] = screen.getAllByText('US-02', { selector: 'span' });
    await user.click(key);
    await user.click(title);

    expect(onOpen).toHaveBeenCalledTimes(2);
    expect(onToggle).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: DELIVERY_COPY.openItem('US-02') })).toHaveAttribute('data-item-key', 'US-02');
  });

  it('has no inline edit on double-click', async () => {
    const { user } = renderRow('US-02');

    await user.dblClick(screen.getByRole('button', { name: DELIVERY_COPY.openItem('US-02') }));

    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  });

  it('expands with the chevron only', async () => {
    const { user, onToggle, onOpen } = renderRow('US-01');

    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.toggleRow('US-01') }));

    expect(onToggle).toHaveBeenCalledTimes(1);
    expect(onOpen).not.toHaveBeenCalled();
  });

  it('opens an epic like any other item', async () => {
    const { user, onToggle, onOpen } = renderRow('EP-01');

    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.openItem('EP-01') }));

    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onToggle).not.toHaveBeenCalled();
  });

  it('still opens a read-only row, without the handle and delete', async () => {
    const { user, onOpen } = renderRow('US-02', true);

    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.openItem('US-02') }));

    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('button', { name: DELIVERY_COPY.dragHandle('US-02') })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: DELIVERY_COPY.deleteItem('US-02') })).not.toBeInTheDocument();
  });
});
