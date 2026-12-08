import { questionParts } from './questionParts';

describe('questionParts', () => {
  it('splits the lead-in from the question', () => {
    expect(questionParts('Ctx\n\nQ?')).toEqual({ lead: ['Ctx'], question: 'Q?' });
  });

  it('keeps several lead paragraphs in order', () => {
    expect(questionParts('A\n\nB\n\nQ?')).toEqual({ lead: ['A', 'B'], question: 'Q?' });
  });

  it('takes a single paragraph as the question', () => {
    expect(questionParts('Q?')).toEqual({ lead: [], question: 'Q?' });
  });
});
