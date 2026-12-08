import type { DocumentSummary } from '@/types/api';
import { generatedAt, projectSlug, specsZipName, writingLabel } from './specsFiles';

function document(doc: string, latest: number, createdAt: string[]): DocumentSummary {
  return {
    doc,
    display_name: `${doc} name`,
    file_name: `${doc}.md`,
    latest_version: latest,
    versions: createdAt.map((created_at, index) => ({ version: createdAt.length - index, stage_no: 1, created_at })),
  };
}

describe('projectSlug', () => {
  it.each([
    ['Rapid Cart', 'rapid-cart'],
    ['  Loyalty tiers & rewards! ', 'loyalty-tiers-rewards'],
    ['API v2', 'api-v2'],
    ['Café Ops', 'cafe-ops'],
    ['!!!', 'project'],
  ])('%s → %s', (name, slug) => {
    expect(projectSlug(name)).toBe(slug);
  });
});

describe('specsZipName', () => {
  it('names the zip after the project and run', () => {
    expect(specsZipName('Rapid Cart', 2)).toBe('rapid-cart-run-2-specs.zip');
  });
});

describe('generatedAt', () => {
  it('is the newest created_at across the latest versions', () => {
    const documents = [
      document('specification', 2, ['2026-10-13T08:52:00Z', '2026-10-13T08:36:00Z']),
      document('hld', 2, ['2026-10-13T08:55:00Z', '2026-10-14T09:00:00Z']),
    ];
    expect(generatedAt(documents)).toBe('2026-10-13T08:55:00Z');
  });

  it('is null without documents', () => {
    expect(generatedAt([])).toBeNull();
  });
});

describe('writingLabel', () => {
  const documents = [document('hld', 1, ['2026-10-13T08:36:00Z'])];

  it('uses the display name of the document being written', () => {
    expect(writingLabel('hld', documents)).toBe('Writing hld name…');
  });

  it('falls back to the agent name, then to the specs', () => {
    expect(writingLabel('lld', documents)).toBe('Writing lld…');
    expect(writingLabel(null, documents)).toBe('Writing the specs…');
  });
});
