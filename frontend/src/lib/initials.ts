const EMAIL_SEPARATOR = '@';
const NAME_WORD_SEPARATOR = /\s+/;
const EMAIL_WORD_SEPARATOR = /[._-]+/;

/** Initials from a display name, or from an email's local part: first and last words, else one letter. */
export function initials(nameOrEmail: string): string {
  const trimmed = nameOrEmail.trim();
  if (!trimmed) throw new Error('Cannot make initials from a blank name');

  const isEmail = trimmed.includes(EMAIL_SEPARATOR);
  const source = isEmail ? trimmed.split(EMAIL_SEPARATOR)[0] : trimmed;
  const words = source.split(isEmail ? EMAIL_WORD_SEPARATOR : NAME_WORD_SEPARATOR).filter(Boolean);
  if (words.length === 0) throw new Error(`Cannot make initials from "${nameOrEmail}"`);

  const first = Array.from(words[0])[0];
  const last = words.length > 1 ? Array.from(words[words.length - 1])[0] : '';
  return `${first}${last}`.toUpperCase();
}
