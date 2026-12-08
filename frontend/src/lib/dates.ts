import { differenceInCalendarDays, format, isValid, parseISO } from 'date-fns';

// Dates travel as ISO strings and are formatted only here.
export const DATE_PATTERN = 'MMM d, yyyy';
const ISO_DATE_PATTERN = 'yyyy-MM-dd';
export const TIMESTAMP_PATTERN = "MMM d, yyyy 'at' HH:mm";
export const RANGE_SEPARATOR = ' – ';

const DAYS_LIMIT = 10;
const WEEKS_LIMIT = 45;
const DAYS_PER_WEEK = 7;
const DAYS_PER_MONTH = 30;

function parse(iso: string): Date {
  const date = parseISO(iso);
  if (!isValid(date)) throw new Error(`Invalid ISO date: "${iso}"`);
  return date;
}

function about(count: number, unit: string): string {
  return `About ${count} ${unit}${count === 1 ? '' : 's'}`;
}

export function formatDate(iso: string): string {
  return format(parse(iso), DATE_PATTERN);
}

export function formatDateRange(startIso: string, endIso: string): string {
  return `${formatDate(startIso)}${RANGE_SEPARATOR}${formatDate(endIso)}`;
}

export function formatTimestamp(iso: string): string {
  return format(parse(iso), TIMESTAMP_PATTERN);
}

/** Approximate length from start to end, counted in calendar days (end − start). */
export function formatDuration(startIso: string, endIso: string): string {
  const days = differenceInCalendarDays(parse(endIso), parse(startIso));
  if (days < 0) throw new Error(`End date "${endIso}" is before start date "${startIso}"`);
  if (days < DAYS_LIMIT) return about(days, 'day');
  if (days < WEEKS_LIMIT) return about(Math.round(days / DAYS_PER_WEEK), 'week');
  return about(Math.round(days / DAYS_PER_MONTH), 'month');
}

/** The local calendar day of `date` as an ISO date string. */
export function toIsoDate(date: Date): string {
  return format(date, ISO_DATE_PATTERN);
}

/** The local midnight of an ISO date string, for date pickers. */
export function fromIsoDate(iso: string): Date {
  return parse(iso);
}
