const SCHEME_PATTERN = /^[a-z][a-z0-9+.-]*:\/\//i;
const WHITESPACE_PATTERN = /\s/;
const TRAILING_SLASHES = /\/+$/;
const GIT_SUFFIX = /\.git$/;
const DEFAULT_SCHEME = 'https://';
const ALLOWED_PROTOCOLS = ['http:', 'https:'];

export interface RepoLink {
  /** The full URL that is sent to the backend. */
  url: string;
  /** Last path segment without `.git`, shown on the chip. */
  name: string;
}

// `URL.parse` would do this, but browsers older than 2024 don't have it.
function toUrl(value: string): URL | null {
  try {
    return new URL(value);
  } catch {
    return null;
  }
}

/** Follows the backend's rule (`git_reader._validate_and_redact`); `null` when the link isn't a repository URL. */
export function parseRepoLink(input: string): RepoLink | null {
  const trimmed = input.trim();
  if (!trimmed || WHITESPACE_PATTERN.test(trimmed)) return null;

  const url = (SCHEME_PATTERN.test(trimmed) ? trimmed : `${DEFAULT_SCHEME}${trimmed}`).replace(TRAILING_SLASHES, '');
  const parsed = toUrl(url);
  if (!parsed || !ALLOWED_PROTOCOLS.includes(parsed.protocol)) return null;

  const lastSegment = parsed.pathname.split('/').filter(Boolean).at(-1);
  const name = lastSegment?.replace(GIT_SUFFIX, '');
  return name ? { url, name } : null;
}
