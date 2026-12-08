import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { TooltipProvider } from '@/components/ui/tooltip';
import { START_COPY } from '../constants';
import { StartForm } from './StartForm';

function renderForm(fixedTitle?: string) {
  render(
    <TooltipProvider>
      <StartForm fixedTitle={fixedTitle} text="Idea" onBack={vi.fn()} onStart={vi.fn()} />
    </TooltipProvider>,
  );
}

describe('StartForm', () => {
  it.each([
    ['a new project with no name', undefined, START_COPY.nameFirst],
    ['a new run with no end date', 'Rapid Search · Run 2', START_COPY.pickEndFirst],
  ])('says why Start the run is disabled for %s', async (_case, fixedTitle, reason) => {
    const user = userEvent.setup();
    renderForm(fixedTitle);

    expect(screen.getByRole('button', { name: START_COPY.startRun })).toBeDisabled();
    await user.hover(screen.getByRole('button', { name: START_COPY.startRun }).parentElement!);

    expect(await screen.findByRole('tooltip')).toHaveTextContent(reason);
  });
});
