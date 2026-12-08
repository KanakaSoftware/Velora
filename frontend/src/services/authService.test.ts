import type { MockInstance } from 'vitest';

const BASE = 'http://localhost:8000/v1/auth';
const TOKEN_BODY = { access_token: 'access-1', token_type: 'bearer', expires_in: 900, email: 'dana@example.com' };

/** Records what the service posts, and lets a test deliver a message as if from another tab. */
class FakeChannel extends EventTarget {
  static instances: FakeChannel[] = [];
  posted: unknown[] = [];

  constructor(readonly name: string) {
    super();
    FakeChannel.instances.push(this);
  }

  postMessage(data: unknown) {
    this.posted.push(data);
  }

  close() {}
}

let fetchSpy: MockInstance<typeof fetch>;

/** A fresh module per test, so the in-memory token, timer and in-flight refresh don't leak. */
async function loadService() {
  vi.resetModules();
  return (await import('./authService')).authService;
}

function tokenResponse(overrides: Partial<typeof TOKEN_BODY> = {}) {
  return Response.json({ ...TOKEN_BODY, ...overrides });
}

function errorResponse(status: number, detail: string) {
  return Response.json({ detail }, { status });
}

function setLocks(locks: LockManager | undefined) {
  Object.defineProperty(navigator, 'locks', { value: locks, configurable: true });
}

describe('authService', () => {
  beforeEach(() => {
    FakeChannel.instances = [];
    vi.stubGlobal('BroadcastChannel', FakeChannel);
    fetchSpy = vi.spyOn(globalThis, 'fetch');
    setLocks(undefined);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('signs in, keeps the access token in memory and returns the email', async () => {
    const authService = await loadService();
    fetchSpy.mockResolvedValue(tokenResponse());

    await expect(authService.signIn('dana@example.com', 'secret')).resolves.toEqual({ email: 'dana@example.com' });

    expect(fetchSpy).toHaveBeenCalledWith(`${BASE}/login`, expect.objectContaining({ method: 'POST' }));
    expect(JSON.parse(fetchSpy.mock.calls[0][1]?.body as string)).toEqual({ email: 'dana@example.com', password: 'secret' });
    expect(authService.getAccessToken()).toBe('access-1');
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it('throws AuthError with the status and detail on a failed sign-in', async () => {
    const authService = await loadService();
    fetchSpy.mockResolvedValue(errorResponse(429, 'Too many failed attempts.'));

    const error = await authService.signIn('dana@example.com', 'secret').catch((e: unknown) => e);

    // `loadService` re-imports the module graph, so compare with that copy of the class.
    const { AuthError } = await import('./authError');
    expect(error).toBeInstanceOf(AuthError);
    expect(error).toMatchObject({ status: 429, detail: 'Too many failed attempts.' });
    expect(authService.getAccessToken()).toBeNull();
  });

  it('sends the refresh cookie on every call', async () => {
    const authService = await loadService();
    fetchSpy.mockImplementation(async (input) =>
      String(input).endsWith('/config') ? Response.json({ provider: 'single', provider_name: null }) : tokenResponse(),
    );

    await authService.getConfig();
    await authService.signIn('dana@example.com', 'secret');
    await authService.exchange('code');
    await authService.refresh();
    await authService.signOut();

    expect(fetchSpy).toHaveBeenCalledTimes(5);
    for (const [, init] of fetchSpy.mock.calls) expect(init?.credentials).toBe('include');
  });

  describe('refresh', () => {
    it('shares one request between concurrent callers', async () => {
      const authService = await loadService();
      fetchSpy.mockResolvedValue(tokenResponse());

      const [first, second] = await Promise.all([authService.refresh(), authService.refresh()]);

      expect(fetchSpy).toHaveBeenCalledOnce();
      expect(fetchSpy).toHaveBeenCalledWith(`${BASE}/refresh`, expect.anything());
      expect(first).toEqual({ email: 'dana@example.com' });
      expect(second).toBe(first);
    });

    it('runs inside the velora-auth-refresh lock', async () => {
      const request = vi.fn((_name: string, task: () => Promise<unknown>) => task());
      setLocks({ request } as unknown as LockManager);
      const authService = await loadService();
      fetchSpy.mockResolvedValue(tokenResponse());

      await authService.refresh();

      expect(request).toHaveBeenCalledOnce();
      expect(request.mock.calls[0][0]).toBe('velora-auth-refresh');
      expect(fetchSpy).toHaveBeenCalledOnce();
    });

    it('still runs where Web Locks are missing', async () => {
      const authService = await loadService();
      fetchSpy.mockResolvedValue(tokenResponse());

      await expect(authService.refresh()).resolves.toEqual({ email: 'dana@example.com' });
    });

    it('returns null and drops the token on a 401', async () => {
      const authService = await loadService();
      fetchSpy.mockResolvedValueOnce(tokenResponse()).mockResolvedValueOnce(errorResponse(401, 'Session expired'));
      await authService.signIn('dana@example.com', 'secret');

      await expect(authService.refresh()).resolves.toBeNull();
      expect(authService.getAccessToken()).toBeNull();
    });

    it("throws, and keeps the token, when the backend can't be reached", async () => {
      const authService = await loadService();
      fetchSpy.mockResolvedValueOnce(tokenResponse()).mockRejectedValueOnce(new TypeError('Failed to fetch'));
      await authService.signIn('dana@example.com', 'secret');

      await expect(authService.refresh()).rejects.toThrow('Failed to fetch');
      expect(authService.getAccessToken()).toBe('access-1');
    });

    it('refreshes 60 seconds before the access token expires', async () => {
      vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
      const authService = await loadService();
      fetchSpy.mockResolvedValueOnce(tokenResponse()).mockResolvedValueOnce(tokenResponse({ access_token: 'access-2' }));
      await authService.signIn('dana@example.com', 'secret');

      await vi.advanceTimersByTimeAsync((900 - 60) * 1000 - 1);
      expect(fetchSpy).toHaveBeenCalledOnce();

      await vi.advanceTimersByTimeAsync(1);
      expect(fetchSpy).toHaveBeenLastCalledWith(`${BASE}/refresh`, expect.anything());
      await vi.waitFor(() => expect(authService.getAccessToken()).toBe('access-2'));
    });
  });

  describe('signOut', () => {
    it('clears the token and tells other tabs', async () => {
      const authService = await loadService();
      fetchSpy.mockResolvedValueOnce(tokenResponse()).mockResolvedValueOnce(new Response(null, { status: 204 }));
      await authService.signIn('dana@example.com', 'secret');

      await authService.signOut();

      expect(fetchSpy).toHaveBeenLastCalledWith(`${BASE}/logout`, expect.objectContaining({ method: 'POST' }));
      expect(authService.getAccessToken()).toBeNull();
      expect(FakeChannel.instances[0].name).toBe('velora-auth');
      expect(FakeChannel.instances[0].posted).toEqual(['signed-out']);
    });

    it('clears the token even when the request fails', async () => {
      const authService = await loadService();
      fetchSpy.mockResolvedValueOnce(tokenResponse()).mockRejectedValueOnce(new TypeError('Failed to fetch'));
      await authService.signIn('dana@example.com', 'secret');

      await expect(authService.signOut()).resolves.toBeUndefined();

      expect(authService.getAccessToken()).toBeNull();
      expect(FakeChannel.instances[0].posted).toEqual(['signed-out']);
    });
  });

  it('clears the token and calls the listener when another tab signs out', async () => {
    const authService = await loadService();
    fetchSpy.mockResolvedValue(tokenResponse());
    await authService.signIn('dana@example.com', 'secret');
    const listener = vi.fn();
    const unsubscribe = authService.onSignedOutElsewhere(listener);

    FakeChannel.instances[0].dispatchEvent(new MessageEvent('message', { data: 'something-else' }));
    expect(listener).not.toHaveBeenCalled();

    FakeChannel.instances[0].dispatchEvent(new MessageEvent('message', { data: 'signed-out' }));
    expect(listener).toHaveBeenCalledOnce();
    expect(authService.getAccessToken()).toBeNull();

    unsubscribe();
    FakeChannel.instances[0].dispatchEvent(new MessageEvent('message', { data: 'signed-out' }));
    expect(listener).toHaveBeenCalledOnce();
  });
});
