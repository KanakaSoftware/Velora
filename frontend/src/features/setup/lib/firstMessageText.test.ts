import { firstMessageText } from './firstMessageText';

describe('firstMessageText', () => {
  it('prefers the full description over its first-line note', () => {
    expect(firstMessageText('Help buyers', 'Help buyers\nGuest browsing stays')).toBe('Help buyers\nGuest browsing stays');
  });

  it('falls back to the note', () => {
    expect(firstMessageText(' Adds saved cards ', '')).toBe('Adds saved cards');
  });

  it('is empty when both are blank', () => {
    expect(firstMessageText(' ', ' ')).toBe('');
  });
});
