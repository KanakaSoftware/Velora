import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { COMPOSER_COPY } from '@/constants/composer';
import { settingsApi } from '@/features/settings/api/settingsApi';
import { RUN_BLOCK_COPY, SETTINGS_COPY } from '@/features/settings/constants';
import { NO_MODEL, READY_SETTINGS } from '@/features/settings/test/fixtures';
import { makeSignedInStore, renderWithProviders } from '@/test/renderWithProviders';
import type { SettingsOut, SetupState } from '@/types/api';
import StartPage from './StartPage';

/** A store whose cached setup state and settings answer without the backend. */
async function storeWith(state: SetupState, settings: SettingsOut) {
  const store = makeSignedInStore();
  await store.dispatch(settingsApi.util.upsertQueryData('getSetup', undefined, { state }));
  await store.dispatch(settingsApi.util.upsertQueryData('getSettings', undefined, settings));
  return store;
}

describe('StartPage', () => {
  it('blocks Start until an AI model is set, with Open Settings', async () => {
    const user = userEvent.setup();
    renderWithProviders(<StartPage />, { store: await storeWith('ready', { ...READY_SETTINGS, model: NO_MODEL }) });

    await user.type(screen.getByRole('textbox'), 'A checkout flow');

    expect(screen.getByText(RUN_BLOCK_COPY.modelNotSet)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: SETTINGS_COPY.openSettings })).toHaveAttribute('href', '/app/settings');
    expect(screen.getByRole('button', { name: COMPOSER_COPY.send })).toBeDisabled();
  });

  it('lets Start send once the database and the model are set', async () => {
    const user = userEvent.setup();
    renderWithProviders(<StartPage />, { store: await storeWith('ready', READY_SETTINGS) });

    await user.type(screen.getByRole('textbox'), 'A checkout flow');

    expect(screen.queryByText(RUN_BLOCK_COPY.modelNotSet)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: COMPOSER_COPY.send })).toBeEnabled();
  });
});
