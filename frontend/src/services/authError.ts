/** A non-2xx answer from a `/v1/auth` route; `detail` is the backend's message when it sent one. */
export class AuthError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string | null,
  ) {
    super(detail ?? `Auth request failed with HTTP ${status}`);
    this.name = 'AuthError';
  }
}
