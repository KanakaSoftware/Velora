import type { RunStatusDocument } from '@/types/api';
import { changedDocs } from './statusDocuments';

function statusDocument(doc: string, version: number): RunStatusDocument {
  return { doc, version, stage_no: 1 };
}

const PRD_V1 = statusDocument('prd', 1);
const HLD_V1 = statusDocument('hld', 1);
const HLD_V2 = statusDocument('hld', 2);

describe('changedDocs', () => {
  it('ignores the order of the documents', () => {
    expect(changedDocs([HLD_V1, PRD_V1], [PRD_V1, HLD_V1])).toEqual([]);
  });

  it('returns a document that was added', () => {
    expect(changedDocs([PRD_V1], [PRD_V1, HLD_V1])).toEqual(['hld']);
  });

  it('returns a document whose version bumped', () => {
    expect(changedDocs([PRD_V1, HLD_V1], [PRD_V1, HLD_V2])).toEqual(['hld']);
  });

  it('returns every document when there were none before', () => {
    expect(changedDocs([], [PRD_V1, HLD_V1])).toEqual(['prd', 'hld']);
  });

  it('ignores documents not yet written in a new stage', () => {
    expect(changedDocs([PRD_V1, HLD_V1], [])).toEqual([]);
  });
});
