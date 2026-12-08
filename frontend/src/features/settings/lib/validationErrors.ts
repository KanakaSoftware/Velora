import { BAD_REQUEST_STATUS, CONFLICT_STATUS, errorDetail, UNPROCESSABLE_STATUS } from '@/api/errorDetail';
import { SETTINGS_COPY, VALUE_ERROR_PREFIX } from '../constants';
import type { FieldErrors } from '../types';

const BODY_LOC = 'body';

interface ValidationEntry {
  loc: unknown[];
  msg: string;
}

/** What a failed Test or Save shows: a message at the top of the card, and messages under fields. */
export interface SectionError {
  message: string | null;
  fieldErrors: FieldErrors;
}

function isValidationEntry(value: unknown): value is ValidationEntry {
  if (typeof value !== 'object' || value === null) return false;
  const { loc, msg } = value as { loc?: unknown; msg?: unknown };
  return Array.isArray(loc) && typeof msg === 'string';
}

/** FastAPI's 422 list: `["body", field]` goes under the field; `["body"]` (a multi-field validator) to the top, unprefixed. */
function validationError(entries: unknown[]): SectionError {
  const fieldErrors: FieldErrors = {};
  const formMessages: string[] = [];
  entries.filter(isValidationEntry).forEach(({ loc, msg }) => {
    const field = loc[0] === BODY_LOC ? loc[1] : undefined;
    if (typeof field === 'string') fieldErrors[field] = msg;
    else formMessages.push(msg.startsWith(VALUE_ERROR_PREFIX) ? msg.slice(VALUE_ERROR_PREFIX.length) : msg);
  });
  return { message: formMessages.length > 0 ? formMessages.join(' ') : null, fieldErrors };
}

/** 400 and 409 show `detail`; a 422 maps to fields; anything else is a generic failure. */
export function sectionError(error: unknown): SectionError {
  const detail = errorDetail(error, BAD_REQUEST_STATUS) ?? errorDetail(error, CONFLICT_STATUS);
  if (detail) return { message: detail, fieldErrors: {} };
  const { status, data } = (error ?? {}) as { status?: unknown; data?: { detail?: unknown } };
  if (status === UNPROCESSABLE_STATUS && Array.isArray(data?.detail)) return validationError(data.detail);
  return { message: SETTINGS_COPY.requestFailed, fieldErrors: {} };
}
