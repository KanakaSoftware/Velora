import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { MockInstance } from 'vitest';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { ProjectOut } from '@/types/api';
import { PROJECT_COPY } from '../constants';
import { ProjectNameHeader } from './ProjectNameHeader';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn().mockReturnValue(null), refresh: vi.fn().mockResolvedValue(null) },
}));

const PROJECT: ProjectOut = {
  id: 'p1',
  name: 'Webshop',
  description: null,
  status: 'draft',
  run_count: 0,
  latest_run: null,
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-10-01T00:00:00Z',
};

async function startEditing(newName: string) {
  const user = userEvent.setup();
  renderWithProviders(<ProjectNameHeader project={PROJECT} />);
  await user.click(screen.getByRole('button', { name: PROJECT_COPY.editName }));
  const input = screen.getByRole('textbox', { name: PROJECT_COPY.nameLabel });
  await user.clear(input);
  await user.type(input, newName);
  return user;
}

describe('ProjectNameHeader', () => {
  let fetchSpy: MockInstance<typeof fetch>;

  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json(PROJECT));
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows the full name as a tooltip', () => {
    renderWithProviders(<ProjectNameHeader project={PROJECT} />);
    expect(screen.getByRole('heading', { name: PROJECT.name })).toHaveAttribute('title', PROJECT.name);
  });

  it('cancels with Escape without saving', async () => {
    const user = await startEditing('Storefront');

    await user.keyboard('{Escape}');

    expect(screen.getByRole('heading', { name: PROJECT.name })).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('cancels with the cancel button without saving', async () => {
    const user = await startEditing('Storefront');

    await user.click(screen.getByRole('button', { name: PROJECT_COPY.cancel }));

    expect(screen.getByRole('heading', { name: PROJECT.name })).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('saves with the save button', async () => {
    const user = await startEditing('Storefront');

    await user.click(screen.getByRole('button', { name: PROJECT_COPY.save }));

    await waitFor(() => expect(fetchSpy).toHaveBeenCalledOnce());
  });
});
