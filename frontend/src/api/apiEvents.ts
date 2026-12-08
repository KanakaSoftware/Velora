/** `unauthorized`: a 401 survived the token refresh. `database_not_configured`: a 503, as data routes answer without a working database. */
type ApiEvent = 'unauthorized' | 'database_not_configured';
type ApiEventListener = (event: ApiEvent) => void;

const listeners = new Set<ApiEventListener>();

export function onApiEvent(listener: ApiEventListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function emitApiEvent(event: ApiEvent): void {
  listeners.forEach((l) => l(event));
}
