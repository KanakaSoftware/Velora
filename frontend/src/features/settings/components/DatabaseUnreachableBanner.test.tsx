import { screen } from '@testing-library/react';
import { renderWithProviders } from '@/test/renderWithProviders';
import { routes } from '@/routes/paths';
import { RUN_BLOCK_COPY, SETTINGS_COPY } from '../constants';
import { CONNECTION_ERROR } from '../test/fixtures';
import { DatabaseUnreachableBanner } from './DatabaseUnreachableBanner';

describe('DatabaseUnreachableBanner', () => {
  it("shows the backend's detail and a link to Settings", () => {
    renderWithProviders(<DatabaseUnreachableBanner detail={CONNECTION_ERROR} />);

    expect(screen.getByText(CONNECTION_ERROR)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: SETTINGS_COPY.openSettings })).toHaveAttribute('href', routes.settings());
  });

  it('falls back to its own message without a detail', () => {
    renderWithProviders(<DatabaseUnreachableBanner />);

    expect(screen.getByText(RUN_BLOCK_COPY.databaseUnreachable)).toBeInTheDocument();
  });
});
