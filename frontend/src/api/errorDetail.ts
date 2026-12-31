/** A missing, expired or rejected access token, or a sign-in with the wrong credentials. */
export const UNAUTHORIZED_STATUS = 401;
/** The sign-in route's lockout after too many failed attempts. */
export const TOO_MANY_REQUESTS_STATUS = 429;
/** HTTP status of a request the resource's current state doesn't allow. */
export const CONFLICT_STATUS = 409;
/** The backend answers 400 when a settings test fails on save, and when uploaded files can't be used. */
export const BAD_REQUEST_STATUS = 400;
/** A missing resource, e.g. a document saved in a storage the user no longer uses. */
export const NOT_FOUND_STATUS = 404;
/** FastAPI's validation error; `detail` is a message or a list of field errors. */
export const UNPROCESSABLE_STATUS = 422;
/** Data routes answer 503 while the user has no working database. */
export const UNAVAILABLE_STATUS = 503;

/** The `detail` of an RTK Query error with this HTTP status, when it is a message (FastAPI's 409 and 422 bodies). */
export function errorDetail(error: unknown, status: number): string | undefined {
  if (typeof error !== 'object' || error === null) return undefined;
  const { status: errorStatus, data } = error as { status?: unknown; data?: { detail?: unknown } };
  return errorStatus === status && typeof data?.detail === 'string' ? data.detail : undefined;
}

/** The `code` of an RTK Query error with this HTTP status, e.g. `confirm_required`. */
export function errorCode(error: unknown, status: number): string | undefined {
  if (typeof error !== 'object' || error === null) return undefined;
  const { status: errorStatus, data } = error as { status?: unknown; data?: { code?: unknown } };
  return errorStatus === status && typeof data?.code === 'string' ? data.code : undefined;
}
