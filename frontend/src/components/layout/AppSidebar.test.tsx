import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { SIDEBAR_STORAGE_KEY } from '@/constants/storage';
import { makeSignedInStore, renderWithProviders } from '@/test/renderWithProviders';
import { AppLayout } from './AppLayout';

function renderShell(path = '/app/projects/rapid-cart') {
  return renderWithProviders(
    <Routes>
      <Route path="*" element={<AppLayout />} />
    </Routes>,
    { store: makeSignedInStore(), initialEntries: [path] },
  );
}

describe('AppSidebar', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('selects New project on /app', () => {
    renderShell('/app');

    expect(screen.getByRole('link', { name: 'New project' })).toHaveAttribute('data-active', 'true');
  });

  it('collapses to the rail and remembers it', async () => {
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole('button', { name: 'Collapse sidebar' }));

    expect(localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBe('false');
    expect(screen.getByRole('button', { name: 'Expand sidebar' })).toBeInTheDocument();
  });

  it('opens collapsed when that was stored', () => {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, 'false');
    renderShell();

    expect(screen.getByRole('button', { name: 'Expand sidebar' })).toBeInTheDocument();
  });

  it('opens expanded when storage is blocked', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    renderShell();

    expect(screen.getByRole('button', { name: 'Collapse sidebar' })).toBeInTheDocument();
  });
});
