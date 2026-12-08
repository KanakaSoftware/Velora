import { useEffect, useRef } from 'react';
import { useStore } from 'react-redux';
import { toast } from 'sonner';
import { setUser, setAuthInitialized } from '@/store/authSlice';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import type { AppDispatch, RootState } from '@/store/store';
import { onApiEvent } from '@/api/apiEvents';
import { baseApi } from '@/api/baseApi';
import { routes } from '@/routes/paths';
import { authService } from '@/services/authService';

const SESSION_EXPIRED_MESSAGE = 'Your session has expired. Please sign in again.';
/** Several requests can fail at once; the id keeps it to one toast. */
const SESSION_EXPIRED_TOAST_ID = 'session-expired';

/** Signs in from the refresh cookie, so a reload keeps the session; a backend that can't be reached counts as signed out. */
async function restoreSession(dispatch: AppDispatch): Promise<void> {
  const user = await authService.refresh().catch(() => null);
  dispatch(setUser(user));
  dispatch(setAuthInitialized());
}

/** Owns the session outside the auth pages: restore on start, expiry, sign-out from other tabs, cache reset. */
export default function AuthListener() {
  const dispatch = useAppDispatch();
  const store = useStore<RootState>();
  const email = useAppSelector((state) => state.auth.user?.email ?? null);
  const previousEmail = useRef<string | null>(null);

  useEffect(() => {
    // Mounted outside the router, hence `window.location`. `/auth/complete` signs in with its
    // one-time code and sets `authInitialized` itself.
    if (window.location.pathname === routes.authComplete()) return;
    void restoreSession(dispatch);
  }, [dispatch]);

  useEffect(() => {
    const unsubscribeUnauthorized = onApiEvent((event) => {
      // Already signed out: there's no session to expire, so no message either.
      if (event !== 'unauthorized' || !store.getState().auth.isAuthenticated) return;
      toast.error(SESSION_EXPIRED_MESSAGE, { id: SESSION_EXPIRED_TOAST_ID });
      void authService.signOut();
      dispatch(setUser(null));
    });
    // `ProtectedRoute` then sends this tab to sign-in.
    const unsubscribeSignedOut = authService.onSignedOutElsewhere(() => dispatch(setUser(null)));

    return () => {
      unsubscribeUnauthorized();
      unsubscribeSignedOut();
    };
  }, [dispatch, store]);

  useEffect(() => {
    if (email === previousEmail.current) return;
    previousEmail.current = email;
    // Drop the previous user's cached server data on sign-in, sign-out or a switch of account. Runs after
    // the render that applied `setUser`, so on sign-out protected pages unmount first instead of
    // refetching without a token.
    dispatch(baseApi.util.resetApiState());
  }, [dispatch, email]);

  return null;
}
