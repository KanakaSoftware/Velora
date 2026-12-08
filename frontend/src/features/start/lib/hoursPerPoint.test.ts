import { HOURS_PER_POINT_COPY, MAX_HOURS_PER_POINT } from '../constants';
import { hoursPerPointError } from './hoursPerPoint';

describe('hoursPerPointError', () => {
  it('accepts more than 0 and at most 40 hours, decimals included', () => {
    ['8', ' 4 ', '0.5', String(MAX_HOURS_PER_POINT)].forEach((value) => expect(hoursPerPointError(value)).toBeNull());
  });

  it('rejects anything else', () => {
    ['', '0', '-1', 'abc', '.5', String(MAX_HOURS_PER_POINT + 0.1)].forEach((value) =>
      expect(hoursPerPointError(value)).toBe(HOURS_PER_POINT_COPY.error),
    );
  });
});
