import { URL_PASSWORD_MASK } from '../constants';
import type { FormValues } from '../types';

const URL_FIELD = 'url';

/** `user:***@` as the backend renders a saved password inside a URL. */
const MASKED_PASSWORD = `:${URL_PASSWORD_MASK}@`;
const EMPTY_PASSWORD = ':@';

/**
 * The URL field's next value. Once any other part of a loaded URL changes, `***` no longer stands for the
 * saved password, so it's removed and the user types the password again.
 */
export function clearPasswordMask(loaded: string, next: string): string {
  if (next === loaded || !next.includes(MASKED_PASSWORD)) return next;
  return next.replace(MASKED_PASSWORD, EMPTY_PASSWORD);
}

/** The database card's field normaliser: only the URL field changes. */
export function normalizeDatabaseField(name: string, next: string, loaded: FormValues): string {
  return name === URL_FIELD ? clearPasswordMask(loaded[URL_FIELD] ?? '', next) : next;
}
