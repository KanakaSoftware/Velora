import { SETTINGS_COPY } from '../constants';
import {
  CONNECTION_ERROR,
  DATABASE_WITH_ERROR,
  DEFAULT_STORAGE,
  MANAGED,
  NEEDS_DATABASE,
  NO_DATABASE,
  SAVED_OPENAI,
  SAVED_POSTGRES,
  UNREADABLE_DATABASE,
  UNREADABLE_DATABASE_ERROR,
} from '../test/fixtures';
import { isDatabaseSet, sectionError, sectionNotes } from './sections';

describe('isDatabaseSet', () => {
  it('recognises a saved database by its kind', () => {
    expect(isDatabaseSet(SAVED_POSTGRES)).toBe(true);
    expect(isDatabaseSet(NO_DATABASE)).toBe(false);
    expect(isDatabaseSet(UNREADABLE_DATABASE)).toBe(false);
    expect(isDatabaseSet(MANAGED)).toBe(false);
  });
});

describe('sectionError', () => {
  it("is the backend's error, or null", () => {
    expect(sectionError(DATABASE_WITH_ERROR)).toBe(CONNECTION_ERROR);
    expect(sectionError(UNREADABLE_DATABASE)).toBe(UNREADABLE_DATABASE_ERROR);
    expect(sectionError(SAVED_POSTGRES)).toBeNull();
    expect(sectionError(MANAGED)).toBeNull();
  });
});

describe('sectionNotes', () => {
  it('warns when the saved key can’t be read', () => {
    expect(sectionNotes({ ...SAVED_OPENAI, readable: false })).toEqual([SETTINGS_COPY.unreadable]);
  });

  it('leaves an unreadable section with an error to that error', () => {
    expect(sectionNotes(UNREADABLE_DATABASE)).toEqual([]);
  });

  it('has nothing to say for a card that waits, is managed, or is fine', () => {
    expect(sectionNotes(NEEDS_DATABASE)).toEqual([]);
    expect(sectionNotes(MANAGED)).toEqual([]);
    expect(sectionNotes(DEFAULT_STORAGE)).toEqual([]);
  });
});
