import { API_BASE_URL } from '@/api/config';
import { UNAUTHORIZED_STATUS } from '@/api/errorDetail';
import { API_PATHS } from '@/api/paths';
import type { AuthUser } from '@/store/authSlice';
import type { AuthConfigOut, TokenOut } from '@/types/api';
import { AuthError } from './authError';

/** Held by one tab's refresh at a time, so two tabs never send the same refresh cookie. */
const REFRESH_LOCK_NAME = 'velora-auth-refresh';
const AUTH_CHANNEL_NAME = 'velora-auth';
const SIGNED_OUT_MESSAGE = 'signed-out';
/** The access token is refreshed this long before it expires, so active users never see a 401. */
const REFRESH_LEAD_SECONDS = 60;
const MS_PER_SECOND = 1000;

type HttpMethod = 'GET' | 'POST';

// In memory only, never Redux or browser storage.
let accessToken: string | null = null;
let refreshTimer: ReturnType<typeof setTimeout> | undefined;
let refreshInFlight: Promise<AuthUser | null> | null = null;
/** `undefined` until first use; `null` where the browser has no BroadcastChannel. */
let authChannel: BroadcastChannel | null | undefined;

/** Calls an auth route with the refresh cookie; throws `AuthError` on a non-2xx answer. */
async function authRequest(method: HttpMethod, path: string, body?: unknown): Promise<Response> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    credentials: 'include',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new AuthError(response.status, await readDetail(response));
  return response;
}

/** FastAPI's `detail` message, or `null` when the body has none. */
async function readDetail(response: Response): Promise<string | null> {
  try {
    const { detail } = (await response.json()) as { detail?: unknown };
    return typeof detail === 'string' ? detail : null;
  } catch {
    return null;
  }
}

/** POSTs to a route that answers with a token response, and keeps the new access token. */
async function requestSession(path: string, body?: unknown): Promise<AuthUser> {
  const response = await authRequest('POST', path, body);
  return storeSession((await response.json()) as TokenOut);
}

function storeSession({ access_token, expires_in, email }: TokenOut): AuthUser {
  accessToken = access_token;
  scheduleRefresh(expires_in);
  return { email };
}

function clearSession(): void {
  accessToken = null;
  clearTimeout(refreshTimer);
  refreshTimer = undefined;
}

function scheduleRefresh(expiresInSeconds: number): void {
  clearTimeout(refreshTimer);
  const delaySeconds = Math.max(expiresInSeconds - REFRESH_LEAD_SECONDS, 0);
  refreshTimer = setTimeout(() => {
    // A failed early refresh is retried by baseQuery when a request then gets a 401.
    authService.refresh().catch(() => undefined);
  }, delaySeconds * MS_PER_SECOND);
}

/** Runs the task under the cross-tab refresh lock, or directly where Web Locks are missing. */
async function withRefreshLock(task: () => Promise<AuthUser | null>): Promise<AuthUser | null> {
  // Without the lock, the backend's 30 s grace window absorbs refreshes that overlap across tabs.
  if (!navigator.locks) return task();
  return await navigator.locks.request(REFRESH_LOCK_NAME, task);
}

/** The new session, or `null` (and no token) when the refresh cookie is missing, expired or revoked. */
async function requestRefresh(): Promise<AuthUser | null> {
  try {
    return await requestSession(API_PATHS.authRefresh());
  } catch (error) {
    if (!(error instanceof AuthError) || error.status !== UNAUTHORIZED_STATUS) throw error;
    clearSession();
    return null;
  }
}

/** One channel per tab, so a tab never receives its own `signed-out` message. */
function getAuthChannel(): BroadcastChannel | null {
  if (authChannel === undefined) {
    authChannel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel(AUTH_CHANNEL_NAME);
  }
  return authChannel;
}

export const authService = {
  async getConfig(): Promise<AuthConfigOut> {
    const response = await authRequest('GET', API_PATHS.authConfig());
    return (await response.json()) as AuthConfigOut;
  },

  /** Single-account sign-in; throws `AuthError` with the status (401 wrong credentials, 429 locked out). */
  signIn(email: string, password: string): Promise<AuthUser> {
    return requestSession(API_PATHS.authLogin(), { email, password });
  },

  /** Leaves the app for the provider's sign-in page; it comes back on `/auth/complete` or `/sign-in?error=`. */
  startOAuth(): void {
    window.location.assign(`${API_BASE_URL}${API_PATHS.authOAuthStart()}`);
  },

  /** Trades the OAuth callback's one-time code for a session. */
  exchange(code: string): Promise<AuthUser> {
    return requestSession(API_PATHS.authExchange(), { code });
  },

  /**
   * A new access token from the refresh cookie; `null` when the session is over. Concurrent callers in a
   * tab share one request, and tabs take turns. Throws when the backend can't be reached.
   */
  refresh(): Promise<AuthUser | null> {
    refreshInFlight ??= withRefreshLock(requestRefresh).finally(() => {
      refreshInFlight = null;
    });
    return refreshInFlight;
  },

  /** Ends the session on the backend and in every tab. Never throws: the local session is cleared regardless. */
  async signOut(): Promise<void> {
    try {
      await authRequest('POST', API_PATHS.authLogout());
    } catch {
      // The backend session then expires on its own; this tab's token is gone either way.
    } finally {
      clearSession();
      getAuthChannel()?.postMessage(SIGNED_OUT_MESSAGE);
    }
  },

  getAccessToken(): string | null {
    return accessToken;
  },

  /** Calls the listener, after clearing this tab's token, when another tab signs out. Returns the unsubscribe. */
  onSignedOutElsewhere(listener: () => void): () => void {
    const channel = getAuthChannel();
    if (!channel) return () => undefined;
    const handleMessage = (event: MessageEvent) => {
      if (event.data !== SIGNED_OUT_MESSAGE) return;
      clearSession();
      listener();
    };
    channel.addEventListener('message', handleMessage);
    return () => channel.removeEventListener('message', handleMessage);
  },
};
