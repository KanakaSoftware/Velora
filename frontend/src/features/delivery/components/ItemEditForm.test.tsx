import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { makeTask } from '@/test/tasks';
import { DELIVERY_COPY, PRIORITY_LABELS } from '../constants';
import { ItemEditForm } from './ItemEditForm';

const story = makeTask('US-01', 'story', 'EP-01', 0, { acceptance_criteria: ['First', 'Second', 'Third'] });

describe('ItemEditForm acceptance criteria', () => {
  it('keeps the focused row when a row above it is removed', async () => {
    const user = userEvent.setup();
    render(<ItemEditForm task={story} pointsEditable={false} onSave={vi.fn()} />);

    const third = screen.getByLabelText(DELIVERY_COPY.criterionLabel(3));
    third.focus();
    screen.getByRole('button', { name: DELIVERY_COPY.removeCriterion(2) }).click();

    expect(third).toBeInTheDocument();
    expect(third).toHaveFocus();
    expect(third).toHaveValue('Third');
    await user.type(third, '!');
    expect(screen.getByLabelText(DELIVERY_COPY.criterionLabel(2))).toHaveValue('Third!');
  });

  it('adds an empty row after the existing ones', async () => {
    const user = userEvent.setup();
    render(<ItemEditForm task={story} pointsEditable={false} onSave={vi.fn()} />);

    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.addCriterion }));

    expect(screen.getByLabelText(DELIVERY_COPY.criterionLabel(4))).toHaveValue('');
  });
});

describe('ItemEditForm title and points', () => {
  const leaf = makeTask('ST-01', 'subtask', 'T-01', 0, { title: 'Debounce', estimate: 1 });

  it('saves only the changed title and points', async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<ItemEditForm task={leaf} pointsEditable onSave={onSave} />);

    await user.clear(screen.getByRole('textbox', { name: DELIVERY_COPY.titleLabel }));
    await user.type(screen.getByRole('textbox', { name: DELIVERY_COPY.titleLabel }), 'Debounce keys');
    await user.clear(screen.getByRole('textbox', { name: DELIVERY_COPY.pointsLabel }));
    await user.type(screen.getByRole('textbox', { name: DELIVERY_COPY.pointsLabel }), '2.5');
    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.save }));

    expect(onSave).toHaveBeenCalledWith({ title: 'Debounce keys', estimate: 2.5 });
  });

  it('shows the errors and does not save invalid input', async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<ItemEditForm task={leaf} pointsEditable onSave={onSave} />);

    await user.clear(screen.getByRole('textbox', { name: DELIVERY_COPY.titleLabel }));
    await user.type(screen.getByRole('textbox', { name: DELIVERY_COPY.pointsLabel }), '.55');
    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.save }));

    expect(screen.getByText(DELIVERY_COPY.titleError)).toBeInTheDocument();
    expect(screen.getByText(DELIVERY_COPY.pointsError)).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });

  it('shows a points error only after Save, then clears it as soon as the value is fixed', async () => {
    const user = userEvent.setup();
    render(<ItemEditForm task={leaf} pointsEditable onSave={vi.fn()} />);
    const points = screen.getByRole('textbox', { name: DELIVERY_COPY.pointsLabel });

    await user.type(points, '.55');
    expect(screen.queryByText(DELIVERY_COPY.pointsError)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.save }));
    expect(screen.getByText(DELIVERY_COPY.pointsError)).toBeInTheDocument();
    await user.type(points, '{Backspace}');
    expect(screen.queryByText(DELIVERY_COPY.pointsError)).not.toBeInTheDocument();
  });

  it('has no points field for an item with children', () => {
    render(<ItemEditForm task={story} pointsEditable={false} onSave={vi.fn()} />);

    expect(screen.queryByRole('textbox', { name: DELIVERY_COPY.pointsLabel })).not.toBeInTheDocument();
  });
});

describe('ItemEditForm for an epic', () => {
  const epic = makeTask('EP-01', 'epic', null, 0, { title: 'Quick product discovery' });

  it('edits the title, description and priority only', async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<ItemEditForm task={epic} pointsEditable={false} onSave={onSave} />);

    expect(screen.queryByRole('textbox', { name: DELIVERY_COPY.pointsLabel })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: DELIVERY_COPY.addCriterion })).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: DELIVERY_COPY.type })).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: DELIVERY_COPY.persona })).not.toBeInTheDocument();

    const priority = screen.getByRole('combobox', { name: DELIVERY_COPY.priority });
    expect(priority).toHaveTextContent(DELIVERY_COPY.noPriority);
    await user.click(priority);
    await user.click(screen.getByRole('option', { name: PRIORITY_LABELS.high }));
    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.save }));

    expect(onSave).toHaveBeenCalledWith({ priority: 'high' });
  });

  it('clears the priority with None', async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<ItemEditForm task={{ ...epic, priority: 'low' }} pointsEditable={false} onSave={onSave} />);

    await user.click(screen.getByRole('combobox', { name: DELIVERY_COPY.priority }));
    await user.click(screen.getByRole('option', { name: DELIVERY_COPY.noPriority }));
    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.save }));

    expect(onSave).toHaveBeenCalledWith({ priority: null });
  });
});

describe('ItemEditForm saved note', () => {
  const leaf = makeTask('ST-01', 'subtask', 'T-01', 0, { title: 'Debounce', estimate: 1 });

  async function saveTitle(result: boolean) {
    const user = userEvent.setup();
    render(<ItemEditForm task={leaf} pointsEditable onSave={vi.fn().mockResolvedValue(result)} />);
    await user.type(screen.getByRole('textbox', { name: DELIVERY_COPY.titleLabel }), '!');
    await user.click(screen.getByRole('button', { name: DELIVERY_COPY.save }));
    return user;
  }

  it('shows "Saved" once the backend confirms, and hides it when typing again', async () => {
    const user = await saveTitle(true);

    expect(await screen.findByRole('status')).toHaveTextContent(DELIVERY_COPY.saved);
    await user.type(screen.getByRole('textbox', { name: DELIVERY_COPY.titleLabel }), '!');
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('shows no "Saved" when saving failed', async () => {
    await saveTitle(false);

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
