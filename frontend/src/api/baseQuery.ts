import { fetchBaseQuery, type BaseQueryFn, type FetchArgs, type FetchBaseQueryError } from '@reduxjs/toolkit/query/react';
import { authService } from '@/services/authService';
import type { AuthUser } from '@/store/authSlice';
import { API_BASE_URL, REQUEST_TIMEOUT_MS } from './config';
import { emitApiEvent } from './apiEvents';
import { UNAUTHORIZED_STATUS, UNAVAILABLE_STATUS } from './errorDetail';

const rawBaseQuery = fetchBaseQuery({
  baseUrl: API_BASE_URL,
  timeout: REQUEST_TIMEOUT_MS,
  prepareHeaders: (headers) => {
    const token = authService.getAccessToken();
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    return headers;
  },
});

/** The refreshed session, or `null` when it's over or the backend can't be reached. */
async function refreshOrNull(): Promise<AuthUser | null> {
  try {
    return await authService.refresh();
  } catch {
    return null;
  }
}

/**
 * `fetchBaseQuery` that, on a 401, refreshes the session and retries once, and signs the user out only if
 * that fails too. A 503 asks the app to re-read the setup state. Errors keep RTK's `{ status, data }` shape.
 */
export const baseQuery: BaseQueryFn<string | FetchArgs, unknown, FetchBaseQueryError> = async (
  args,
  api,
  extraOptions,
) => {
  let result = await rawBaseQuery(args, api, extraOptions);
  if (result.error?.status === UNAVAILABLE_STATUS) emitApiEvent('database_not_configured');
  if (result.error?.status !== UNAUTHORIZED_STATUS) return result;

  // The retry's `prepareHeaders` reads the token the refresh has just stored.
  if (await refreshOrNull()) result = await rawBaseQuery(args, api, extraOptions);
  if (result.error?.status === UNAUTHORIZED_STATUS) emitApiEvent('unauthorized');
  return result;
};
