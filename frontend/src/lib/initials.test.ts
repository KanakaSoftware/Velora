import { initials } from './initials';

describe('initials', () => {
  it.each([
    ['Rapid Cart', 'RC'],
    ['dana.kessler@northwind.io', 'DK'],
    ['dana_kessler@northwind.io', 'DK'],
    ['dana-kessler@northwind.io', 'DK'],
    ['Mary Ann Smith', 'MS'],
    ['  rapid   cart  ', 'RC'],
    ['Dana', 'D'],
    ['dana@northwind.io', 'D'],
    ['𠮷田 太郎', '𠮷太'],
  ])('%s gives %s', (input, expected) => {
    expect(initials(input)).toBe(expected);
  });

  it('throws on blank input', () => {
    expect(() => initials('   ')).toThrow('Cannot make initials from a blank name');
  });
});
