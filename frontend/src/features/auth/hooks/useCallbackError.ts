import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AUTH_QUERY_KEYS } from '@/routes/paths';
import { CALLBACK_ERRORS, SIGN_IN_FALLBACK_ERROR } from '../constants';

/** The fixed banner text for an `?error=` value; the value itself is never shown. */
function callbackErrorMessage(error: string | null): string | null {
  if (error === null) return null;
  return CALLBACK_ERRORS.get(error) ?? SIGN_IN_FALLBACK_ERROR;
}

/** The banner for the OAuth callback's `?error=`, read once on mount; the parameter is then removed from the URL. */
export function useCallbackError(): string | null {
  const [searchParams, setSearchParams] = useSearchParams();
  const [message] = useState(() => callbackErrorMessage(searchParams.get(AUTH_QUERY_KEYS.error)));

  useEffect(() => {
    if (!searchParams.has(AUTH_QUERY_KEYS.error)) return;
    setSearchParams(
      (params) => {
        params.delete(AUTH_QUERY_KEYS.error);
        return params;
      },
      { replace: true },
    );
  }, [searchParams, setSearchParams]);

  return message;
}
