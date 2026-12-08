import type { DocumentSummary, IsoTimestamp } from '@/types/api';
import { FALLBACK_PROJECT_SLUG, SPECS_COPY } from '../constants';

const COMBINING_MARKS = /\p{M}/gu;
const NON_ALPHANUMERIC_RUNS = /[^a-z0-9]+/g;
const EDGE_DASHES = /^-+|-+$/g;

/** Lower-case ASCII letters and digits (accents dropped), with every other run of characters as one `-`. */
export function projectSlug(name: string): string {
  const ascii = name.normalize('NFKD').replace(COMBINING_MARKS, '').toLowerCase();
  const slug = ascii.replace(NON_ALPHANUMERIC_RUNS, '-').replace(EDGE_DASHES, '');
  return slug || FALLBACK_PROJECT_SLUG;
}

/** `{project-slug}-run-{n}-specs.zip`. */
export function specsZipName(projectName: string, runNumber: number): string {
  return `${projectSlug(projectName)}-run-${runNumber}-specs.zip`;
}

/** The newest `created_at` across each document's latest version, or `null` without documents. */
export function generatedAt(documents: DocumentSummary[]): IsoTimestamp | null {
  const timestamps = documents
    .map(({ versions, latest_version }) => versions.find(({ version }) => version === latest_version)?.created_at)
    .filter((timestamp): timestamp is IsoTimestamp => timestamp !== undefined);
  if (timestamps.length === 0) return null;
  return timestamps.reduce((newest, timestamp) => (Date.parse(timestamp) > Date.parse(newest) ? timestamp : newest));
}

/** "Writing {name}…" for the agent at work, by its document's display name when that is known. */
export function writingLabel(activeAgent: string | null, documents: DocumentSummary[]): string {
  if (!activeAgent) return SPECS_COPY.writingSpecs;
  const name = documents.find(({ doc }) => doc === activeAgent)?.display_name ?? activeAgent;
  return SPECS_COPY.writing(name);
}
