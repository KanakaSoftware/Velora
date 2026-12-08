import type { BaseQueryApi } from '@reduxjs/toolkit/query';
import type { MockInstance } from 'vitest';
import { authService } from '@/services/authService';
import { onApiEvent } from './apiEvents';
import { baseQuery } from './baseQuery';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn(), refresh: vi.fn() },
}));

const getAccessToken = vi.mocked(authService.getAccessToken);
const refresh = vi.mocked(authService.refresh);

const API: BaseQueryApi = {
  signal: new AbortController().signal,
  abort: () => undefined,
  dispatch: () => undefined,
  getState: () => ({}),
  extra: undefined,
  endpoint: 'test',
  type: 'query',
};

let fetchSpy: MockInstance<typeof fetch>;
let events: string[];
let unsubscribe: () => void;

function unauthorized() {
  return Response.json({ detail: 'Not authenticated' }, { status: 401 });
}

function authorizationOf(call: number): string | null {
  return (fetchSpy.mock.calls[call][0] as Request).headers.get('Authorization');
}

describe('baseQuery', () => {
  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, 'fetch');
    getAccessToken.mockReset().mockReturnValue('access-1');
    refresh.mockReset();
    events = [];
    unsubscribe = onApiEvent((event) => events.push(event));
  });

  afterEach(() => {
    unsubscribe();
    vi.restoreAllMocks();
  });

  it('sends the access token as a bearer header', async () => {
    fetchSpy.mockResolvedValue(Response.json({ ok: true }));

    await baseQuery('/v1/projects', API, {});

    expect(authorizationOf(0)).toBe('Bearer access-1');
  });

  it('sends no header when there is no token', async () => {
    getAccessToken.mockReturnValue(null);
    fetchSpy.mockResolvedValue(Response.json({ ok: true }));

    await baseQuery('/v1/projects', API, {});

    expect(authorizationOf(0)).toBeNull();
  });

  it('refreshes once and retries once on a 401', async () => {
    fetchSpy.mockResolvedValueOnce(unauthorized()).mockResolvedValueOnce(Response.json({ ok: true }));
    refresh.mockImplementation(async () => {
      getAccessToken.mockReturnValue('access-2');
      return { email: 'dana@example.com' };
    });

    const result = await baseQuery('/v1/projects', API, {});

    expect(result.data).toEqual({ ok: true });
    expect(refresh).toHaveBeenCalledOnce();
    expect(fetchSpy).toHaveBeenCalledTimes(2);
    expect(authorizationOf(1)).toBe('Bearer access-2');
    expect(events).toEqual([]);
  });

  it('emits unauthorized when the retry is a 401 too', async () => {
    fetchSpy.mockResolvedValueOnce(unauthorized()).mockResolvedValueOnce(unauthorized());
    refresh.mockResolvedValue({ email: 'dana@example.com' });

    await baseQuery('/v1/projects', API, {});

    expect(fetchSpy).toHaveBeenCalledTimes(2);
    expect(events).toEqual(['unauthorized']);
  });

  it.each([
    ['returns null', () => refresh.mockResolvedValue(null)],
    ['throws', () => refresh.mockRejectedValue(new TypeError('Failed to fetch'))],
  ])('emits unauthorized without retrying when the refresh %s', async (_case, arrangeRefresh) => {
    fetchSpy.mockResolvedValue(unauthorized());
    arrangeRefresh();

    await baseQuery('/v1/projects', API, {});

    expect(fetchSpy).toHaveBeenCalledOnce();
    expect(events).toEqual(['unauthorized']);
  });
});
