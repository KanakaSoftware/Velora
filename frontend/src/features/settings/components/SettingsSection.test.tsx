import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { MockInstance } from 'vitest';
import { renderWithProviders } from '@/test/renderWithProviders';
import { CHANGE_DATABASE_COPY, FIELD_CHECK_COPY, SETTINGS_COPY, SWITCH_STORAGE_COPY } from '../constants';
import { SECTION_SPECS } from '../sectionSpecs';
import {
  CONNECTION_ERROR,
  DATABASE_WITH_ERROR,
  DEFAULT_STORAGE,
  MANAGED,
  NEEDS_DATABASE,
  NO_DATABASE,
  SAVED_OPENAI,
  SAVED_POSTGRES,
  SAVED_S3,
  UNREADABLE_DATABASE,
  UNREADABLE_DATABASE_ERROR,
} from '../test/fixtures';
import { SettingsSection } from './SettingsSection';

const SAVE = { name: SETTINGS_COPY.save };
const EDIT = { name: SETTINGS_COPY.edit };
const CANCEL = { name: SETTINGS_COPY.cancel };

describe('SettingsSection', () => {
  let fetchSpy: MockInstance<typeof fetch>;

  beforeEach(() => {
    fetchSpy = vi.spyOn(globalThis, 'fetch');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows only the managed note for a section set in .env', () => {
    renderWithProviders(<SettingsSection name="model" section={MANAGED} />);

    expect(screen.getByText(SETTINGS_COPY.managed)).toBeInTheDocument();
    expect(screen.queryByRole('button', SAVE)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', EDIT)).not.toBeInTheDocument();
  });

  it('disables the model card until a database is set', () => {
    renderWithProviders(<SettingsSection name="model" section={NEEDS_DATABASE} />);

    expect(screen.getByText(SETTINGS_COPY.needsDatabase)).toBeInTheDocument();
    expect(screen.getByRole('button', SAVE)).toBeDisabled();
  });

  it('collapses a saved section to its summary, and Edit opens the form until Cancel', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="model" section={SAVED_OPENAI} />);

    expect(screen.getByText('OpenAI · gpt-4.1')).toBeInTheDocument();
    expect(screen.queryByRole('button', SAVE)).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', EDIT));
    expect(screen.getByLabelText('Model')).toHaveValue('gpt-4.1');
    expect(screen.getByLabelText('API key')).toHaveAttribute('placeholder', '•••• 3f9a');

    await user.type(screen.getByLabelText('Model'), '-mini');
    await user.click(screen.getByRole('button', CANCEL));
    expect(screen.queryByLabelText('Model')).not.toBeInTheDocument();

    // Cancel dropped the edit.
    await user.click(screen.getByRole('button', EDIT));
    expect(screen.getByLabelText('Model')).toHaveValue('gpt-4.1');
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('keeps a card open, with no Edit or Cancel, while it needs action', () => {
    renderWithProviders(<SettingsSection name="database" section={NO_DATABASE} />);
    expect(screen.getByText(SETTINGS_COPY.notSet)).toBeInTheDocument();
    expect(screen.getByRole('button', SAVE)).toBeInTheDocument();
    expect(screen.queryByRole('button', CANCEL)).not.toBeInTheDocument();
  });

  it('shows the database title and hint', () => {
    renderWithProviders(<SettingsSection name="database" section={NO_DATABASE} />);

    expect(screen.getByRole('heading', { name: SECTION_SPECS.database.title })).toBeInTheDocument();
    expect(screen.getByText(SECTION_SPECS.database.hint ?? '')).toBeInTheDocument();
  });

  it('keeps a saved database with an error open, filled, with the error on top', () => {
    renderWithProviders(<SettingsSection name="database" section={DATABASE_WITH_ERROR} />);

    expect(screen.getByRole('alert')).toHaveTextContent(CONNECTION_ERROR);
    expect(screen.getByLabelText('Host')).toHaveValue('db.internal');
    expect(screen.queryByRole('button', EDIT)).not.toBeInTheDocument();
  });

  it('shows an empty PostgreSQL form for an unreadable database, and requires the password', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="database" section={UNREADABLE_DATABASE} />);

    expect(screen.getByRole('alert')).toHaveTextContent(UNREADABLE_DATABASE_ERROR);
    expect(screen.queryByText(SETTINGS_COPY.unreadable)).not.toBeInTheDocument();
    expect(screen.getByLabelText('Host')).toHaveValue('');

    await user.type(screen.getByLabelText('Host'), 'db.internal');
    // The card itself is also labelled "Database", by its heading.
    await user.type(screen.getByLabelText('Database', { selector: 'input' }), 'velora');
    await user.type(screen.getByLabelText('Username'), 'accel');
    await user.click(screen.getByRole('button', SAVE));

    expect(screen.getByText(FIELD_CHECK_COPY.required('Password'))).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('requires a new key when the saved one can’t be read', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="model" section={{ ...SAVED_OPENAI, readable: false }} />);

    await user.click(screen.getByRole('button', SAVE));

    expect(screen.getByText(SETTINGS_COPY.unreadable)).toBeInTheDocument();
    expect(screen.getByText(FIELD_CHECK_COPY.required('API key'))).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('shows a failed check under its field and sends nothing', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="database" section={NO_DATABASE} />);

    await user.type(screen.getByLabelText('Port'), '99999');
    await user.click(screen.getByRole('button', SAVE));

    expect(screen.getByText(FIELD_CHECK_COPY.port)).toBeInTheDocument();
    expect(screen.getByText(FIELD_CHECK_COPY.required('Host'))).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('asks before changing a saved database, and Cancel sends nothing', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="database" section={SAVED_POSTGRES} />);

    await user.click(screen.getByRole('button', EDIT));
    await user.click(screen.getByRole('button', SAVE));
    const dialog = await screen.findByRole('alertdialog', { name: CHANGE_DATABASE_COPY.title });
    expect(dialog).not.toHaveTextContent(/restart/i);

    await user.click(within(dialog).getByRole('button', CANCEL));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it('shows the default folder with no path to type', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="storage" section={DEFAULT_STORAGE} />);

    expect(screen.getByText(SETTINGS_COPY.defaultStorage)).toBeInTheDocument();
    await user.click(screen.getByRole('button', EDIT));
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  });

  it('asks before moving files to another bucket', async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="storage" section={SAVED_S3} />);

    await user.click(screen.getByRole('button', EDIT));
    await user.clear(screen.getByLabelText('Storage URL'));
    await user.type(screen.getByLabelText('Storage URL'), 's3://docs-2');
    await user.click(screen.getByRole('button', SAVE));

    expect(await screen.findByRole('alertdialog', { name: SWITCH_STORAGE_COPY.title })).toBeInTheDocument();
  });

  it("refuses a storage URL whose scheme isn't the chosen provider's", async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsSection name="storage" section={SAVED_S3} />);

    await user.click(screen.getByRole('button', EDIT));
    await user.clear(screen.getByLabelText('Storage URL'));
    await user.type(screen.getByLabelText('Storage URL'), 'gs://docs');
    await user.click(screen.getByRole('button', SAVE));

    expect(await screen.findByText(FIELD_CHECK_COPY.prefix('s3://'))).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
