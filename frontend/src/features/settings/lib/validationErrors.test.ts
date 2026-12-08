import { SETTINGS_COPY } from '../constants';
import { sectionError } from './validationErrors';

describe('sectionError', () => {
  it('maps a field entry under its field and a body entry to the top, without its prefix', () => {
    const error = {
      status: 422,
      data: {
        detail: [
          { loc: ['body', 'port'], msg: 'Input should be less than or equal to 65535' },
          { loc: ['body'], msg: 'Value error, host, database, username required for postgresql' },
        ],
      },
    };

    expect(sectionError(error)).toEqual({
      message: 'host, database, username required for postgresql',
      fieldErrors: { port: 'Input should be less than or equal to 65535' },
    });
  });

  it("shows a 400 or 409's detail at the top", () => {
    expect(sectionError({ status: 400, data: { detail: 'An API key is required.' } })).toEqual({
      message: 'An API key is required.',
      fieldErrors: {},
    });
    expect(sectionError({ status: 409, data: { detail: 'Managed by the server config.' } }).message).toBe(
      'Managed by the server config.',
    );
  });

  it('falls back to a generic message', () => {
    expect(sectionError({ status: 'FETCH_ERROR', error: 'TypeError' }).message).toBe(SETTINGS_COPY.requestFailed);
    expect(sectionError(undefined).message).toBe(SETTINGS_COPY.requestFailed);
  });
});
