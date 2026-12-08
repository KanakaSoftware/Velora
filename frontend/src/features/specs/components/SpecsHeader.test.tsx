import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from '@/test/renderWithProviders';
import { SPECS_COPY } from '../constants';
import { SpecsHeader } from './SpecsHeader';

function renderHeader(requestChangesBlockedReason: string | null, onRequestChanges = vi.fn()) {
  renderWithProviders(
    <SpecsHeader
      subtitle={null}
      download={null}
      showRequestChanges
      requestChangesBlockedReason={requestChangesBlockedReason}
      onRequestChanges={onRequestChanges}
      canContinue={false}
      continueHint={SPECS_COPY.waitForSpecs}
      starting={false}
      onContinue={vi.fn()}
    />,
  );
  return onRequestChanges;
}

describe('SpecsHeader', () => {
  it('disables Request changes and says why while it is blocked', async () => {
    const user = userEvent.setup();
    renderHeader(SPECS_COPY.waitForSpecs);
    const button = screen.getByRole('button', { name: SPECS_COPY.requestChanges });

    expect(button).toBeDisabled();
    await user.hover(button.parentElement!);
    expect(await screen.findByRole('tooltip')).toHaveTextContent(SPECS_COPY.waitForSpecs);
  });

  it('opens Spec changes when nothing blocks it', async () => {
    const user = userEvent.setup();
    const onRequestChanges = renderHeader(null);

    await user.click(screen.getByRole('button', { name: SPECS_COPY.requestChanges }));

    expect(onRequestChanges).toHaveBeenCalledOnce();
  });
});
