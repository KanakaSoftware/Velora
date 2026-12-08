import { DELIVERY_COPY, MAX_STORY_POINTS, TITLE_MAX_LENGTH } from '../constants';
import { pointsError, titleError } from './planValidation';

describe('planValidation', () => {
  it('accepts a title of 1 to 300 characters', () => {
    expect(titleError('Instant search')).toBeNull();
    expect(titleError('x'.repeat(TITLE_MAX_LENGTH))).toBeNull();
  });

  it('rejects an empty, blank or too long title', () => {
    expect(titleError('')).toBe(DELIVERY_COPY.titleError);
    expect(titleError('   ')).toBe(DELIVERY_COPY.titleError);
    expect(titleError('x'.repeat(TITLE_MAX_LENGTH + 1))).toBe(DELIVERY_COPY.titleError);
  });

  it('accepts 0 to 100 with up to one decimal place', () => {
    ['0', '2.5', '0.1', String(MAX_STORY_POINTS)].forEach((value) => expect(pointsError(value)).toBeNull());
  });

  it('rejects other points', () => {
    ['', '-1', '2.55', '.5', '2.', 'abc', '100.1', String(MAX_STORY_POINTS + 1)].forEach((value) =>
      expect(pointsError(value)).toBe(DELIVERY_COPY.pointsError),
    );
  });
});
