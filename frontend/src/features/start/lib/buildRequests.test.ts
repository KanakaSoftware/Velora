import type { Attachment } from '@/types/attachments';
import { buildMessageBody, runNote } from './buildRequests';

describe('runNote', () => {
  it('is the first line of the description', () => {
    expect(runNote('Line one\nLine two')).toBe('Line one');
  });

  it('is cut to 200 characters', () => {
    expect(runNote('x'.repeat(250))).toHaveLength(200);
  });

  it('ends on a whole word with an ellipsis when cut', () => {
    // 'word ' × 50 is 250 characters; 40 whole words plus '…' fit in 200.
    expect(runNote('word '.repeat(50))).toBe(`${'word '.repeat(40).trimEnd()}…`);
    // The 200th character falls inside 'appointments', so the cut goes back to the space before it.
    expect(runNote('patients, appointments '.repeat(10))).toMatch(/ patients,…$/);
  });

  it('keeps a short line as it is', () => {
    expect(runNote('Build a clinic app')).toBe('Build a clinic app');
  });

  it('is undefined when there is no description', () => {
    expect(runNote('  \n ')).toBeUndefined();
  });
});

describe('buildMessageBody', () => {
  const file = new File(['x'], 'PRD.docx');
  const attachments: Attachment[] = [
    { id: '1', kind: 'notes', title: 'Kickoff', text: 'Goal: search' },
    { id: '2', kind: 'doc', file },
    { id: '3', kind: 'repo', name: 'web', url: 'https://github.com/a/web', branch: 'dev', token: 'secret' },
  ];

  const setup = { startDate: '2026-10-23', endDate: '2026-12-31', note: 'Idea' };

  it('sends the dates, note, composed message, files and repository fields', () => {
    expect(buildMessageBody('Idea', attachments, setup)).toEqual({
      start_date: '2026-10-23',
      target_end_date: '2026-12-31',
      note: 'Idea',
      message: 'Idea\n\n## Meeting notes — Kickoff\nGoal: search',
      files: [file],
      repo_url: 'https://github.com/a/web',
      repo_branch: 'dev',
      repo_token: 'secret',
    });
  });

  it('leaves out what was not added', () => {
    expect(buildMessageBody('', [{ id: '2', kind: 'doc', file }], { startDate: '2026-10-23', endDate: '2026-12-31' })).toEqual({
      start_date: '2026-10-23',
      target_end_date: '2026-12-31',
      note: undefined,
      message: undefined,
      files: [file],
      repo_url: undefined,
      repo_branch: undefined,
      repo_token: undefined,
    });
  });

  it('sends the hours per point when given', () => {
    expect(buildMessageBody('Idea', [], { ...setup, hoursPerPoint: 4 }).hours_per_point).toBe(4);
  });
});
