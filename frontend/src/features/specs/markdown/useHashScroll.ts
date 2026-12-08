import { useEffect } from 'react';

/** Decoded id from a URL hash, or `undefined` when it's empty or malformed. */
function hashTarget(hash: string) {
  try {
    return decodeURIComponent(hash.slice(1)) || undefined;
  } catch {
    return undefined;
  }
}

/**
 * Scrolls to the element named by `location.hash` once, after the first render.
 * Not on later Markdown, so a version written mid-generation doesn't move the reader.
 */
export function useHashScroll() {
  useEffect(() => {
    const id = hashTarget(window.location.hash);
    if (id) document.getElementById(id)?.scrollIntoView();
  }, []);
}
