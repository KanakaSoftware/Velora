import type { RunStatusDocument } from '@/types/api';

/**
 * Docs that are new in `next` or whose version moved since `previous`.
 * Status `documents` lists only the current stage's docs, so one missing from `next` isn't written yet, not removed.
 */
export function changedDocs(previous: RunStatusDocument[], next: RunStatusDocument[]): string[] {
  const previousVersions = new Map(previous.map(({ doc, version }) => [doc, version]));
  return next.filter(({ doc, version }) => previousVersions.get(doc) !== version).map(({ doc }) => doc);
}
