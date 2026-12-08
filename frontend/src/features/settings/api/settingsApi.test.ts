import type { MockInstance } from 'vitest';
import { API_PATHS } from '@/api/paths';
import { makeStore } from '@/store/store';
import { settingsApi } from './settingsApi';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn().mockReturnValue(null), refresh: vi.fn().mockResolvedValue(null) },
}));

const POSTGRES_BODY = { kind: 'postgresql', host: 'db.internal', database: 'velora', username: 'accel' };

function requestUrl(input: Parameters<typeof fetch>[0]): string {
  return input instanceof Request ? input.url : String(input);
}

describe('saveDatabase', () => {
  let fetchSpy: MockInstance<typeof fetch>;

  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, 'fetch');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("drops the whole cache on success, so nothing from the old database stays", async () => {
    fetchSpy.mockImplementation(async (input) =>
      requestUrl(input).endsWith(API_PATHS.setup()) ? Response.json({ state: 'database_required' }) : Response.json({ state: 'ready' }),
    );
    const store = makeStore();
    await store.dispatch(settingsApi.endpoints.getSetup.initiate());
    expect(settingsApi.endpoints.getSetup.select()(store.getState()).data).toBeDefined();

    await store.dispatch(settingsApi.endpoints.saveDatabase.initiate(POSTGRES_BODY));

    expect(settingsApi.endpoints.getSetup.select()(store.getState()).data).toBeUndefined();
  });

  it('keeps the cache when the save fails', async () => {
    fetchSpy.mockImplementation(async (input) =>
      requestUrl(input).endsWith(API_PATHS.setup())
        ? Response.json({ state: 'ready' })
        : Response.json({ detail: 'A run is in progress.' }, { status: 409 }),
    );
    const store = makeStore();
    await store.dispatch(settingsApi.endpoints.getSetup.initiate());

    await store.dispatch(settingsApi.endpoints.saveDatabase.initiate(POSTGRES_BODY));

    expect(settingsApi.endpoints.getSetup.select()(store.getState()).data).toEqual({ state: 'ready' });
  });
});
