import { clearPasswordMask, normalizeDatabaseField } from './databaseUrl';

const LOADED = 'postgresql+asyncpg://accel:***@db.internal:5432/velora';

describe('clearPasswordMask', () => {
  it('removes *** once another part of the URL changes', () => {
    expect(clearPasswordMask(LOADED, 'postgresql+asyncpg://accel:***@db2.internal:5432/velora')).toBe(
      'postgresql+asyncpg://accel:@db2.internal:5432/velora',
    );
  });

  it('keeps the URL when nothing changed or no mask is left', () => {
    expect(clearPasswordMask(LOADED, LOADED)).toBe(LOADED);
    expect(clearPasswordMask(LOADED, 'postgresql+asyncpg://accel:secret@db2.internal/velora')).toBe(
      'postgresql+asyncpg://accel:secret@db2.internal/velora',
    );
  });
});

describe('normalizeDatabaseField', () => {
  it('changes only the URL field', () => {
    expect(normalizeDatabaseField('host', 'a:***@b', { url: LOADED })).toBe('a:***@b');
    expect(normalizeDatabaseField('url', 'x://a:***@b', { url: LOADED })).toBe('x://a:@b');
  });
});
