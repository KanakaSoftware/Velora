import { SECTION_SPECS } from '../sectionSpecs';
import { SAVED_OPENAI, SAVED_S3 } from '../test/fixtures';
import type { FieldSpec } from '../types';
import { isFieldRequired, savedSecret, secretPlaceholder } from './secretRules';

const API_KEY: FieldSpec = { name: 'api_key', label: 'API key', input: 'text', secret: true, required: true };

describe('savedSecret', () => {
  it('keeps the saved key for the saved provider only', () => {
    expect(savedSecret(SECTION_SPECS.model, SAVED_OPENAI, 'openai', 'api_key')).toEqual({ set: true, last4: '3f9a' });
    // Sent empty, the OpenAI key would go to Anthropic.
    expect(savedSecret(SECTION_SPECS.model, SAVED_OPENAI, 'anthropic', 'api_key')).toBeNull();
  });

  it('keeps a storage secret of the same name across providers', () => {
    expect(savedSecret(SECTION_SPECS.storage, SAVED_S3, 's3_compatible', 'secret_access_key')).not.toBeNull();
    expect(savedSecret(SECTION_SPECS.storage, SAVED_S3, 'azure', 'account_key')).toBeNull();
  });

  it("doesn't apply to an unreadable section or nothing saved", () => {
    expect(savedSecret(SECTION_SPECS.model, { ...SAVED_OPENAI, readable: false }, 'openai', 'api_key')).toBeNull();
    expect(savedSecret(SECTION_SPECS.model, null, 'openai', 'api_key')).toBeNull();
  });
});

describe('secretPlaceholder', () => {
  it('shows the last 4 when the backend sends them', () => {
    expect(secretPlaceholder({ set: true, last4: '3f9a' })).toBe('•••• 3f9a');
    expect(secretPlaceholder({ set: true, last4: null })).toBe('••••');
    expect(secretPlaceholder(null)).toBe('');
  });
});

describe('isFieldRequired', () => {
  it('lets a saved secret stand in for a required one', () => {
    expect(isFieldRequired(API_KEY, null)).toBe(true);
    expect(isFieldRequired(API_KEY, { set: true, last4: '3f9a' })).toBe(false);
    expect(isFieldRequired({ ...API_KEY, secret: false }, { set: true, last4: '3f9a' })).toBe(true);
  });

  it('requires a flagged field while the saved section can’t be read', () => {
    const password: FieldSpec = { ...API_KEY, name: 'password', required: false, requiredWhenUnreadable: true };
    expect(isFieldRequired(password, null)).toBe(false);
    expect(isFieldRequired(password, null, true)).toBe(true);
    expect(isFieldRequired({ ...password, requiredWhenUnreadable: false }, null, true)).toBe(false);
  });
});
