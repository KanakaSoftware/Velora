import { screen } from '@testing-library/react';
import { NOT_FOUND_STATUS } from '@/api/errorDetail';
import { renderWithProviders } from '@/test/renderWithProviders';
import { SPECS_COPY } from '../constants';
import { DocumentView } from './DocumentView';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn().mockReturnValue(null), refresh: vi.fn().mockResolvedValue(null) },
}));

const OLD_STORAGE_DETAIL = 'This document was saved in a storage you no longer use.';
const SERVER_ERROR_STATUS = 500;

describe('DocumentView', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows the 404's detail for a document saved in an old storage", async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      Response.json({ detail: OLD_STORAGE_DETAIL }, { status: NOT_FOUND_STATUS }),
    );
    renderWithProviders(<DocumentView runId="r1" doc="hld" />);

    expect(await screen.findByText(OLD_STORAGE_DETAIL)).toBeInTheDocument();
  });

  it('falls back to the generic message for other errors', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json({ detail: 'boom' }, { status: SERVER_ERROR_STATUS }));
    renderWithProviders(<DocumentView runId="r1" doc="hld" />);

    expect(await screen.findByText(SPECS_COPY.documentFailed)).toBeInTheDocument();
  });
});
