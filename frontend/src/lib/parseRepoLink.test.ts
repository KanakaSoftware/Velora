import { parseRepoLink } from './parseRepoLink';

describe('parseRepoLink', () => {
  it('adds https:// when no scheme is given', () => {
    expect(parseRepoLink('github.com/northwind/commerce-web')).toEqual({
      url: 'https://github.com/northwind/commerce-web',
      name: 'commerce-web',
    });
  });

  it('strips trailing slashes and the .git suffix from the name', () => {
    expect(parseRepoLink('https://gitlab.com/acme/api.git/')).toEqual({
      url: 'https://gitlab.com/acme/api.git',
      name: 'api',
    });
  });

  it('trims surrounding whitespace', () => {
    expect(parseRepoLink('  https://github.com/a/b  ')?.url).toBe('https://github.com/a/b');
  });

  it.each([
    ['empty', ''],
    ['blank', '   '],
    ['a non-http scheme', 'ssh://git@github.com/a/b'],
    ['a host with no path', 'https://github.com'],
    ['a host with only a slash', 'https://github.com/'],
    ['inner whitespace', 'github.com/a b/c'],
  ])('rejects %s', (_label, input) => {
    expect(parseRepoLink(input)).toBeNull();
  });
});
