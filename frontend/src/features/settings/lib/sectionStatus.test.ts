import { SETTINGS_COPY } from '../constants';
import {
  DATABASE_WITH_ERROR,
  DEFAULT_STORAGE,
  MANAGED,
  NEEDS_DATABASE,
  NO_DATABASE,
  NO_MODEL,
  SAVED_OPENAI,
  SAVED_POSTGRES,
  SAVED_S3,
  UNREADABLE_DATABASE,
} from '../test/fixtures';
import { isSettled, sectionStatus } from './sectionStatus';

describe('sectionStatus', () => {
  it('summarises a saved database, filling in the default port', () => {
    expect(sectionStatus('database', SAVED_POSTGRES)).toEqual({
      tone: 'saved',
      text: 'PostgreSQL · db.internal:5432/velora',
    });
    expect(sectionStatus('database', { ...SAVED_POSTGRES, kind: 'mysql', port: null })?.text).toBe(
      'MySQL / MariaDB · db.internal:3306/velora',
    );
    expect(sectionStatus('database', { managed_by_config: false, kind: 'sqlite', name: 'velora' })?.text).toBe(
      'SQLite · velora',
    );
    expect(sectionStatus('database', { managed_by_config: false, kind: 'url', url: 'x://u:***@h/db' })?.text).toBe(
      'Other (connection URL) · connection URL',
    );
  });

  it('marks what isn’t set yet', () => {
    expect(sectionStatus('database', NO_DATABASE)).toEqual({ tone: 'pending', text: SETTINGS_COPY.notSet });
    expect(sectionStatus('model', NO_MODEL)).toEqual({ tone: 'pending', text: SETTINGS_COPY.notSet });
  });

  it('summarises a saved model and storage', () => {
    expect(sectionStatus('model', SAVED_OPENAI)?.text).toBe('OpenAI · gpt-4.1');
    expect(sectionStatus('storage', SAVED_S3)?.text).toBe('Amazon S3 · s3://docs');
    expect(
      sectionStatus('storage', { ...SAVED_S3, provider: 'azure', url: 'az://files', account: 'acct' })?.text,
    ).toBe('Azure Blob Storage · az://files');
  });

  it('shows muted text while waiting for the database, or for the default folder', () => {
    expect(sectionStatus('model', NEEDS_DATABASE)).toEqual({ tone: 'muted', text: SETTINGS_COPY.needsDatabase });
    expect(sectionStatus('storage', DEFAULT_STORAGE)).toEqual({
      tone: 'muted',
      text: SETTINGS_COPY.defaultStorage,
    });
  });

  it('shows nothing for a section set in .env', () => {
    expect(sectionStatus('model', MANAGED)).toBeNull();
  });
});

describe('isSettled', () => {
  it('is true for a saved, readable section and for the default folder', () => {
    expect(isSettled('database', SAVED_POSTGRES)).toBe(true);
    expect(isSettled('model', SAVED_OPENAI)).toBe(true);
    expect(isSettled('storage', SAVED_S3)).toBe(true);
    expect(isSettled('storage', DEFAULT_STORAGE)).toBe(true);
  });

  it('is false while the card needs action, has an error, waits, or is managed', () => {
    expect(isSettled('database', NO_DATABASE)).toBe(false);
    expect(isSettled('database', DATABASE_WITH_ERROR)).toBe(false);
    expect(isSettled('database', UNREADABLE_DATABASE)).toBe(false);
    expect(isSettled('model', NO_MODEL)).toBe(false);
    expect(isSettled('model', { ...SAVED_OPENAI, readable: false })).toBe(false);
    expect(isSettled('model', NEEDS_DATABASE)).toBe(false);
    expect(isSettled('model', MANAGED)).toBe(false);
  });
});
