import { DEFAULT_STORAGE, SAVED_S3 } from '../test/fixtures';
import { isStorageSwitch } from './storageSwitch';

const S3_BODY = { provider: 's3', type: 'cloud', url: 's3://docs', region: 'eu-west-1', access_key_id: 'AKIAEXAMPLE' };
const LOCAL_BODY = { provider: 'local', type: 'local' };

describe('isStorageSwitch', () => {
  it('warns when the provider or a location field changes', () => {
    expect(isStorageSwitch(DEFAULT_STORAGE, S3_BODY)).toBe(true);
    expect(isStorageSwitch(SAVED_S3, { ...S3_BODY, url: 's3://docs-2' })).toBe(true);
    expect(isStorageSwitch(SAVED_S3, LOCAL_BODY)).toBe(true);
  });

  it("doesn't warn for a new secret, or for local storage saved again", () => {
    expect(isStorageSwitch(SAVED_S3, { ...S3_BODY, secret_access_key: 'new-secret' })).toBe(false);
    expect(isStorageSwitch(DEFAULT_STORAGE, LOCAL_BODY)).toBe(false);
  });
});
