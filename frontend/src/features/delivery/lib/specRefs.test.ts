import { describe, expect, it } from 'vitest';
import type { SectionOut } from '@/types/api';
import { sectionOf } from './specRefs';

const SECTIONS = [{ id: 'frd.md#Scope', doc: 'frd.md', heading: 'Scope' }] as unknown as SectionOut[];

describe('sectionOf', () => {
  it('uses the section list when the ref is found', () => {
    expect(sectionOf('frd.md#Scope', SECTIONS)).toMatchObject({ doc: 'frd.md', heading: 'Scope' });
  });

  it('falls back to splitting a ref whose section is gone', () => {
    expect(sectionOf('brd.md#Goals', SECTIONS)).toEqual({ doc: 'brd.md', heading: 'Goals' });
  });

  it('uses the whole ref as the heading when it has no separator', () => {
    expect(sectionOf('brd.md', SECTIONS)).toEqual({ doc: 'brd.md', heading: 'brd.md' });
  });
});
