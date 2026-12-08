import { act, waitFor } from '@testing-library/react';
import { toast } from 'sonner';
import { emitApiEvent } from '@/api/apiEvents';
import { authService } from '@/services/authService';
import { makeStore } from '@/store/store';
import { renderWithProviders } from '@/test/renderWithProviders';
import AuthListener from './AuthListener';

vi.mock('@/services/authService', () => ({
  authService: { refresh: vi.fn(), signOut: vi.fn(), onSignedOutElsewhere: vi.fn() },
}));

const refresh = vi.mocked(authService.refresh);
const signOut = vi.mocked(authService.signOut);
const onSignedOutElsewhere = vi.mocked(authService.onSignedOutElsewhere);

const SESSION_EXPIRED_MESSAGE = 'Your session has expired. Please sign in again.';

describe('AuthListener', () => {
  let signedOutElsewhere: () => void;

  beforeEach(() => {
    refresh.mockReset().mockResolvedValue(null);
    signOut.mockReset().mockResolvedValue(undefined);
    onSignedOutElsewhere.mockReset().mockImplementation((listener) => {
      signedOutElsewhere = listener;
      return () => undefined;
    });
    vi.spyOn(toast, 'error');
  });

  afterEach(() => {
    window.history.replaceState(null, '', '/');
    vi.restoreAllMocks();
  });

  it('signs in from the refresh cookie on start', async () => {
    refresh.mockResolvedValue({ email: 'dana@example.com' });
    const { store } = renderWithProviders(<AuthListener />, { store: makeStore() });

    await waitFor(() => expect(store.getState().auth.authInitialized).toBe(true));
    expect(store.getState().auth).toMatchObject({ isAuthenticated: true, user: { email: 'dana@example.com' } });
  });

  it.each([
    ['there is no session', () => refresh.mockResolvedValue(null)],
    ["the backend can't be reached", () => refresh.mockRejectedValue(new TypeError('Failed to fetch'))],
  ])('stays signed out when %s', async (_case, arrangeRefresh) => {
    arrangeRefresh();
    const { store } = renderWithProviders(<AuthListener />, { store: makeStore() });

    await waitFor(() => expect(store.getState().auth.authInitialized).toBe(true));
    expect(store.getState().auth.isAuthenticated).toBe(false);
  });

  it('skips the startup refresh on /auth/complete', async () => {
    window.history.replaceState(null, '', '/auth/complete?code=abc');
    const { store } = renderWithProviders(<AuthListener />, { store: makeStore() });

    await act(async () => {});
    expect(refresh).not.toHaveBeenCalled();
    expect(store.getState().auth.authInitialized).toBe(false);
  });

  it('signs out with one toast when a request stays unauthorized', async () => {
    refresh.mockResolvedValue({ email: 'dana@example.com' });
    const { store } = renderWithProviders(<AuthListener />, { store: makeStore() });
    await waitFor(() => expect(store.getState().auth.isAuthenticated).toBe(true));

    act(() => {
      emitApiEvent('unauthorized');
      emitApiEvent('unauthorized');
    });

    expect(toast.error).toHaveBeenCalledOnce();
    expect(toast.error).toHaveBeenCalledWith(SESSION_EXPIRED_MESSAGE, { id: 'session-expired' });
    expect(signOut).toHaveBeenCalledOnce();
    expect(store.getState().auth.isAuthenticated).toBe(false);
  });

  it('ignores the unauthorized event when already signed out', async () => {
    renderWithProviders(<AuthListener />, { store: makeStore() });
    await waitFor(() => expect(refresh).toHaveBeenCalled());

    act(() => emitApiEvent('unauthorized'));

    expect(toast.error).not.toHaveBeenCalled();
    expect(signOut).not.toHaveBeenCalled();
  });

  it('signs out without a toast when another tab signs out', async () => {
    refresh.mockResolvedValue({ email: 'dana@example.com' });
    const { store } = renderWithProviders(<AuthListener />, { store: makeStore() });
    await waitFor(() => expect(store.getState().auth.isAuthenticated).toBe(true));

    act(() => signedOutElsewhere());

    expect(store.getState().auth.isAuthenticated).toBe(false);
    expect(toast.error).not.toHaveBeenCalled();
    expect(signOut).not.toHaveBeenCalled();
  });
});
