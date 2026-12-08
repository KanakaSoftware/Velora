import { SECTION_SPECS } from '../sectionSpecs';
import { DEFAULT_STORAGE, NO_MODEL, SAVED_POSTGRES, SAVED_S3 } from '../test/fixtures';
import { buildBody, initialValues, savedChoice } from './formValues';

describe('initialValues', () => {
  it('fills the form from the saved section, with secrets empty', () => {
    const values = initialValues(SECTION_SPECS.database, SAVED_POSTGRES);

    expect(values).toMatchObject({ kind: 'postgresql', host: 'db.internal', port: '5432', username: 'accel', password: '' });
  });

  it('starts on the first choice when nothing is saved', () => {
    expect(savedChoice(SECTION_SPECS.database, null)).toBe('postgresql');
    expect(savedChoice(SECTION_SPECS.model, NO_MODEL)).toBe('gemini');
  });

  it('picks the saved cloud provider, or Local folder for local storage', () => {
    expect(savedChoice(SECTION_SPECS.storage, SAVED_S3)).toBe('s3');
    expect(savedChoice(SECTION_SPECS.storage, DEFAULT_STORAGE)).toBe('local');
  });
});

describe('buildBody', () => {
  it("sends only the choice's fields, with the port as a number and empty fields left out", () => {
    const values = { ...initialValues(SECTION_SPECS.database, SAVED_POSTGRES), name: 'ignored', port: '', host: ' db2 ' };

    expect(buildBody(SECTION_SPECS.database, values)).toEqual({
      kind: 'postgresql',
      host: 'db2',
      database: 'velora',
      username: 'accel',
    });
    expect(buildBody(SECTION_SPECS.database, { ...values, port: '6543' }).port).toBe(6543);
  });

  it('sends a SQLite database by name', () => {
    expect(buildBody(SECTION_SPECS.database, { kind: 'sqlite', name: 'velora' })).toEqual({ kind: 'sqlite', name: 'velora' });
  });

  it('sends storage as local or cloud, with the provider the form chose', () => {
    expect(buildBody(SECTION_SPECS.storage, { provider: 'local', url: 's3://ignored' })).toEqual({
      provider: 'local',
      type: 'local',
    });
    expect(buildBody(SECTION_SPECS.storage, { provider: 'azure', url: 'az://docs', account: 'acct' })).toEqual({
      provider: 'azure',
      type: 'cloud',
      url: 'az://docs',
      account: 'acct',
    });
  });

  it("doesn't trim secrets", () => {
    const body = buildBody(SECTION_SPECS.model, { provider: 'openai', model: 'gpt-4.1', api_key: ' sk-key ' });

    expect(body.api_key).toBe(' sk-key ');
  });
});
