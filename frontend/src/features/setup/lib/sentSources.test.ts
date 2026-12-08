import type { ChatEntry } from '@/types/api';
import { sentPrompt, sentSources } from './sentSources';

const LABEL = 'Your description and notes';

function request(extra: Partial<ChatEntry>): ChatEntry {
  return { seq: 1, stage_no: 1, role: 'user', kind: 'request', content: '', created_at: '2026-10-01T00:00:00Z', ...extra };
}

describe('sentSources', () => {
  it('lists the description, each document and the repository', () => {
    const entry = request({
      content: 'Add saved cards',
      attachments: [{ name: 'prd.docx' }, { name: 'notes.md' }],
      repo_url: 'https://github.com/northwind/commerce-web.git',
      repo_branch: 'release/2.4',
    });
    expect(sentSources([entry], LABEL)).toEqual([
      { kind: 'notes', name: LABEL },
      { kind: 'doc', name: 'prd.docx' },
      { kind: 'doc', name: 'notes.md' },
      { kind: 'repo', name: 'commerce-web @ release/2.4' },
    ]);
  });

  it('leaves out an empty description and a missing branch', () => {
    const entry = request({ repo_url: 'https://github.com/a/b' });
    expect(sentSources([entry], LABEL)).toEqual([{ kind: 'repo', name: 'b' }]);
  });

  it('is empty without a request entry', () => {
    expect(sentSources([], LABEL)).toEqual([]);
  });
});

describe('sentPrompt', () => {
  it('is the full request text, line breaks kept', () => {
    const content = 'Build a clinic app\n\n## Meeting notes — Kickoff\nPatients, appointments and billing.';
    expect(sentPrompt([request({ content: `  ${content}\n` })])).toBe(content);
  });

  it('is empty without a request entry', () => {
    expect(sentPrompt([])).toBe('');
  });
});
