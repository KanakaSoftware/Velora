import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { authService } from '@/services/authService';
import { CurrentPath, makeSignedInStore, renderWithProviders, TEST_EMAIL } from '@/test/renderWithProviders';
import { AppLayout } from './AppLayout';

vi.mock('@/services/authService', () => ({
  authService: { signOut: vi.fn().mockResolvedValue(undefined), getAccessToken: vi.fn().mockReturnValue(null) },
}));

function renderShell() {
  return renderWithProviders(
    <>
      <Routes>
        <Route path="/app/*" element={<AppLayout />} />
      </Routes>
      <CurrentPath />
    </>,
    { store: makeSignedInStore(), initialEntries: ['/app'] },
  );
}

describe('AccountMenu', () => {
  it('opens Settings', async () => {
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole('button', { name: `DK ${TEST_EMAIL}` }));
    await user.click(await screen.findByRole('menuitem', { name: 'Settings' }));

    expect(await screen.findByTestId('current-path')).toHaveTextContent('/app/settings');
  });

  it('signs out and lands on sign-in', async () => {
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole('button', { name: `DK ${TEST_EMAIL}` }));
    await user.click(await screen.findByRole('menuitem', { name: 'Sign out' }));

    expect(authService.signOut).toHaveBeenCalledOnce();
    expect(await screen.findByTestId('current-path')).toHaveTextContent('/sign-in');
  });

  it('shows the full email as a tooltip on the account button', () => {
    renderShell();
    expect(screen.getByTitle(TEST_EMAIL)).toHaveTextContent(TEST_EMAIL);
  });
});
