import { useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { BusyLabel } from '@/components/common/BusyLabel';
import { AUTH_QUERY_KEYS, routes } from '@/routes/paths';
import { authService } from '@/services/authService';
import { setAuthInitialized, setUser, type AuthUser } from '@/store/authSlice';
import { useAppDispatch } from '@/store/hooks';
import { AuthLayout } from '../components/AuthLayout';
import { AUTH_COPY, EXCHANGE_FAILED_ERROR } from '../constants';

/** The session for the callback's one-time code; `null` when there's no code or the exchange fails for any reason. */
async function exchangeOrNull(code: string | null): Promise<AuthUser | null> {
  if (!code) return null;
  try {
    return await authService.exchange(code);
  } catch {
    return null;
  }
}

/**
 * `/auth/complete?code=…`: finishes an OAuth sign-in. It owns `authInitialized` on this
 * route, because `AuthListener` skips its startup refresh here.
 */
export default function AuthCompletePage() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  // The code is single-use: StrictMode's second effect run must not exchange it again.
  const hasStarted = useRef(false);

  useEffect(() => {
    if (hasStarted.current) return;
    hasStarted.current = true;

    const code = searchParams.get(AUTH_QUERY_KEYS.code);
    setSearchParams({}, { replace: true });
    void exchangeOrNull(code).then((user) => {
      dispatch(setUser(user));
      dispatch(setAuthInitialized());
      navigate(user ? routes.home() : routes.signIn(EXCHANGE_FAILED_ERROR), { replace: true });
    });
  }, [dispatch, navigate, searchParams, setSearchParams]);

  return (
    <AuthLayout>
      <div className="flex justify-center">
        <BusyLabel label={AUTH_COPY.complete.signingIn} />
      </div>
    </AuthLayout>
  );
}
