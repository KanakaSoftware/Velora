import type { Attachment } from '@/types/attachments';
import { buildProgressSteps } from './buildProgressSteps';

const NOTES: Attachment = { id: 'n', kind: 'notes', title: 'Kickoff', text: 'x' };
const DOC: Attachment = { id: 'd', kind: 'doc', file: new File(['x'], 'PRD-rapid-cart.docx') };
const REPO: Attachment = { id: 'r', kind: 'repo', name: 'commerce-web', url: 'https://github.com/a/commerce-web', branch: 'dev' };

describe('buildProgressSteps', () => {
  it('reads the description, each source in order, then prepares the question', () => {
    expect(buildProgressSteps(true, [REPO, DOC, NOTES])).toEqual([
      'Read your description',
      'Looking through commerce-web',
      'Read PRD-rapid-cart.docx',
      'Read meeting notes',
      'Preparing your first question',
    ]);
  });

  it('sets up the project when there is no description', () => {
    expect(buildProgressSteps(false, [DOC])).toEqual([
      'Set up the project',
      'Read PRD-rapid-cart.docx',
      'Preparing your first question',
    ]);
  });
});
