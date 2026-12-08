import { waitFor } from '@testing-library/react';
import type { MockInstance } from 'vitest';
import { API_PATHS } from '@/api/paths';
import { renderWithProviders } from '@/test/renderWithProviders';
import { settingsApi } from '../api/settingsApi';
import { useSetupState } from './useSetupState';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn().mockReturnValue(null), refresh: vi.fn().mockResolvedValue(null) },
}));

const UNAVAILABLE = 503;
/** Any 503 text re-reads the state; the frontend never matches it. */
const UNKNOWN_DETAIL = 'Some detail the frontend has never seen.';

function requestUrl(input: Parameters<typeof fetch>[0]): string {
  return input instanceof Request ? input.url : String(input);
}

function setupCalls(fetchSpy: MockInstance<typeof fetch>): number {
  return fetchSpy.mock.calls.filter(([input]) => requestUrl(input).endsWith(API_PATHS.setup())).length;
}

function SetupProbe() {
  useSetupState();
  return null;
}

describe('useSetupState', () => {
  let fetchSpy: MockInstance<typeof fetch>;

  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) =>
      requestUrl(input).endsWith(API_PATHS.setup())
        ? Response.json({ state: 'ready' })
        : Response.json({ detail: UNKNOWN_DETAIL }, { status: UNAVAILABLE }),
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('re-reads the setup state on a 503, whatever its detail', async () => {
    const { store } = renderWithProviders(<SetupProbe />);
    await waitFor(() => expect(setupCalls(fetchSpy)).toBe(1));

    await store.dispatch(settingsApi.endpoints.getSettings.initiate());

    await waitFor(() => expect(setupCalls(fetchSpy)).toBe(2));
  });
});
