import { StrictMode } from 'react';
import { screen, waitFor } from '@testing-library/react';
import { Route, Routes, useLocation } from 'react-router-dom';
import ProtectedRoute from '@/components/ProtectedRoute';
import { authService } from '@/services/authService';
import { makeStore } from '@/store/store';
import { renderWithProviders } from '@/test/renderWithProviders';
import AuthCompletePage from './AuthCompletePage';

vi.mock('@/services/authService', () => ({ authService: { exchange: vi.fn() } }));

const exchange = vi.mocked(authService.exchange);
const HOME_TEXT = 'App home';

function CurrentLocation() {
  const { pathname, search } = useLocation();
  return <output data-testid="current-location">{`${pathname}${search}`}</output>;
}

function renderComplete(path: string) {
  const store = makeStore();
  renderWithProviders(
    <StrictMode>
      <Routes>
        <Route path="/auth/complete" element={<AuthCompletePage />} />
        <Route
          path="/app"
          element={
            <ProtectedRoute>
              <p>{HOME_TEXT}</p>
            </ProtectedRoute>
          }
        />
        <Route path="/sign-in" element={<CurrentLocation />} />
      </Routes>
    </StrictMode>,
    { store, initialEntries: [path] },
  );
  return store;
}

describe('AuthCompletePage', () => {
  beforeEach(() => {
    exchange.mockReset();
  });

  it('shows the spinner while signing in', () => {
    exchange.mockReturnValue(new Promise(() => {}));
    renderComplete('/auth/complete?code=abc');

    expect(screen.getByRole('status')).toBeInTheDocument();
    expect(screen.getByText('Signing you in…')).toBeInTheDocument();
  });

  it('exchanges the code once, signs in and renders /app past the guard', async () => {
    exchange.mockResolvedValue({ email: 'dana@example.com' });
    const store = renderComplete('/auth/complete?code=abc');

    expect(await screen.findByText(HOME_TEXT)).toBeInTheDocument();
    expect(exchange).toHaveBeenCalledOnce();
    expect(exchange).toHaveBeenCalledWith('abc');
    expect(store.getState().auth).toMatchObject({
      isAuthenticated: true,
      authInitialized: true,
      user: { email: 'dana@example.com' },
    });
  });

  it('goes to sign-in with the provider error when the exchange fails', async () => {
    exchange.mockRejectedValue(new Error('expired'));
    const store = renderComplete('/auth/complete?code=used');

    expect(await screen.findByTestId('current-location')).toHaveTextContent('/sign-in?error=provider');
    expect(exchange).toHaveBeenCalledOnce();
    expect(store.getState().auth).toMatchObject({ isAuthenticated: false, authInitialized: true });
  });

  it('goes to sign-in with the provider error when there is no code', async () => {
    const store = renderComplete('/auth/complete');

    expect(await screen.findByTestId('current-location')).toHaveTextContent('/sign-in?error=provider');
    expect(exchange).not.toHaveBeenCalled();
    await waitFor(() => expect(store.getState().auth.authInitialized).toBe(true));
  });
});
