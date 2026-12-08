import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { renderWithProviders } from '@/test/renderWithProviders';
import { RunStepper, type StepperStage } from './RunStepper';

const STAGES: StepperStage[] = [
  { stage: 'setup', state: 'done', meta: 'Done', failed: false, lockReason: null, to: '/run/setup' },
  { stage: 'questions', state: 'waiting', meta: 'Waiting for your answer', failed: false, lockReason: null, to: '/run/questions' },
  { stage: 'specs', state: 'current', meta: 'Failed', failed: true, lockReason: null, to: '/run/specs' },
  {
    stage: 'delivery',
    state: 'todo',
    meta: '',
    failed: false,
    lockReason: 'Review the specs and continue first',
    to: '/run/delivery',
  },
];

function renderStepper() {
  return renderWithProviders(
    <Routes>
      <Route path="*" element={<RunStepper stages={STAGES} activeStage="questions" />} />
    </Routes>,
    { initialEntries: ['/run/questions'] },
  );
}

describe('RunStepper', () => {
  it('renders all four states', () => {
    renderStepper();

    expect(screen.getByLabelText('Done')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Pick my Brain/ })).toHaveTextContent('2');
    expect(screen.getByRole('link', { name: /Specs/ })).toHaveTextContent('3');
    expect(screen.getByText('Delivery').closest('[aria-disabled]')).toHaveTextContent('4');
  });

  it('marks the active stage and links the open ones', () => {
    renderStepper();

    expect(screen.getByRole('link', { name: /Pick my Brain/ })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: /Setup/ })).toHaveAttribute('href', '/run/setup');
  });

  it('shows a failed meta in danger text', () => {
    renderStepper();

    expect(screen.getByText('Failed')).toHaveClass('text-danger-text');
    expect(screen.getByText('Waiting for your answer')).toHaveClass('text-muted-foreground');
  });

  it('shows the lock reason on a locked column and ignores clicks', async () => {
    const user = userEvent.setup();
    renderStepper();
    const locked = screen.getByText('Delivery').closest('[aria-disabled]') as HTMLElement;

    expect(screen.queryByRole('link', { name: /Delivery/ })).not.toBeInTheDocument();
    await user.hover(locked);
    expect(await screen.findByRole('tooltip')).toHaveTextContent('Review the specs and continue first');

    await user.click(locked);
    expect(screen.getByRole('link', { name: /Pick my Brain/ })).toHaveAttribute('aria-current', 'page');
  });
});
