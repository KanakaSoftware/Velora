import { DELIVERY_COPY, MAX_STORY_POINTS, TITLE_MAX_LENGTH } from '../constants';

/** A number with at most one decimal place, as the backend stores points. */
const POINTS_FORMAT = /^\d+(\.\d)?$/;

/** The inline error for a plan item title, or `null` when it's valid. */
export function titleError(title: string): string | null {
  const length = title.trim().length;
  return length === 0 || length > TITLE_MAX_LENGTH ? DELIVERY_COPY.titleError : null;
}

/** The inline error for story points typed as text, or `null` when they're valid. */
export function pointsError(value: string): string | null {
  const trimmed = value.trim();
  if (!POINTS_FORMAT.test(trimmed) || Number(trimmed) > MAX_STORY_POINTS) return DELIVERY_COPY.pointsError;
  return null;
}
