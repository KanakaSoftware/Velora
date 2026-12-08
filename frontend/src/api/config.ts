const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL;

if (!configuredBaseUrl) {
  throw new Error('VITE_API_BASE_URL is not set. Point it at the backend, e.g. http://localhost:8000 (see .env.example).');
}

/**
 * The backend's URL, called directly rather than through a dev proxy: the refresh cookie is scoped to
 * `/v1/auth`, so a prefixed path such as `/api/v1/auth` would never send it.
 */
export const API_BASE_URL: string = configuredBaseUrl;

/** `POST /runs/{id}/messages` returns only after Pick my Brain finishes its turn. */
export const REQUEST_TIMEOUT_MS = 180_000;
