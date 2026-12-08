import type { NotesAttachment } from '@/types/attachments';
import { composeFirstMessage } from './composeFirstMessage';

function notes(title: string, text: string): NotesAttachment {
  return { id: title || 'untitled', kind: 'notes', title, text };
}

describe('composeFirstMessage', () => {
  it('puts each note under a heading after the description', () => {
    const message = composeFirstMessage('Help buyers find products fast…', [
      notes('Kickoff call, Oct 12', 'Attendees: product, growth, engineering.'),
    ]);
    expect(message).toBe(
      'Help buyers find products fast…\n\n## Meeting notes — Kickoff call, Oct 12\nAttendees: product, growth, engineering.',
    );
  });

  it('uses a bare heading when the note has no title', () => {
    expect(composeFirstMessage('Idea', [notes('  ', 'Some notes')])).toBe('Idea\n\n## Meeting notes\nSome notes');
  });

  it('joins several notes in order', () => {
    const message = composeFirstMessage('', [notes('A', 'one'), notes('B', 'two')]);
    expect(message).toBe('## Meeting notes — A\none\n\n## Meeting notes — B\ntwo');
  });

  it('returns the trimmed description when there are no notes', () => {
    expect(composeFirstMessage('  Just text  ', [])).toBe('Just text');
  });

  it('returns an empty string for nothing', () => {
    expect(composeFirstMessage('   ', [])).toBe('');
  });
});
