import { FIELD_CHECK_COPY } from '../constants';
import { SECTION_SPECS } from '../sectionSpecs';
import type { FieldSpec } from '../types';
import { fieldError, formErrors } from './fieldChecks';

function field(check: FieldSpec['check'], extra: Partial<FieldSpec> = {}): FieldSpec {
  return { name: 'value', label: 'Value', input: 'text', required: false, check, ...extra };
}

describe('fieldError', () => {
  it('checks ports from 1 to 65535', () => {
    expect(fieldError(field('port'), '5432', false)).toBeNull();
    expect(fieldError(field('port'), '0', false)).toBe(FIELD_CHECK_COPY.port);
    expect(fieldError(field('port'), '65536', false)).toBe(FIELD_CHECK_COPY.port);
    expect(fieldError(field('port'), '54a', false)).toBe(FIELD_CHECK_COPY.port);
  });

  it("checks a field's prefix, e.g. the storage URL's scheme", () => {
    expect(fieldError(field(undefined, { prefix: 'gs://' }), 'gs://docs', true)).toBeNull();
    expect(fieldError(field(undefined, { prefix: 'gs://' }), 's3://docs', true)).toBe(FIELD_CHECK_COPY.prefix('gs://'));
  });

  it('checks URLs and provider/model names', () => {
    expect(fieldError(field('httpUrl'), 'http://localhost:11434', true)).toBeNull();
    expect(fieldError(field('httpUrl'), 'localhost:11434', true)).toBe(FIELD_CHECK_COPY.httpUrl);
    expect(fieldError(field('providerModel'), 'gpt-4.1', true)).toBe(FIELD_CHECK_COPY.providerModel);
    expect(fieldError(field('providerModel'), 'openai/gpt-4.1', true)).toBeNull();
  });

  it('lets an empty optional field pass and names a missing required one', () => {
    expect(fieldError(field('port'), '  ', false)).toBeNull();
    expect(fieldError(field(undefined, { label: 'Host' }), '', true)).toBe(FIELD_CHECK_COPY.required('Host'));
  });
});

describe('formErrors', () => {
  it('requires Host, Database and Username for PostgreSQL', () => {
    const postgres = SECTION_SPECS.database.choices[0].fields;
    const errors = formErrors(postgres, { kind: 'postgresql', host: 'db', port: '99999' }, (spec) => spec.required);

    expect(Object.keys(errors)).toEqual(['port', 'database', 'username']);
  });

  it('requires a Base URL for Ollama', () => {
    const ollama = SECTION_SPECS.model.choices.find(({ value }) => value === 'ollama')?.fields ?? [];

    expect(formErrors(ollama, { model: 'llama3.1:8b', api_base: '' }, (spec) => spec.required)).toEqual({
      api_base: FIELD_CHECK_COPY.required('Base URL'),
    });
  });
});
