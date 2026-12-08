import { HOURS_PER_POINT_COPY, MAX_HOURS_PER_POINT } from '../constants';

const DECIMAL_NUMBER = /^\d+(\.\d+)?$/;

/** The inline error for hours per point typed as text, or `null` when they're valid. */
export function hoursPerPointError(value: string): string | null {
  const trimmed = value.trim();
  const hours = Number(trimmed);
  return DECIMAL_NUMBER.test(trimmed) && hours > 0 && hours <= MAX_HOURS_PER_POINT ? null : HOURS_PER_POINT_COPY.error;
}
