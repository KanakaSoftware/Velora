import type { SectionOut } from '@/types/api';

const SECTION_ID_SEPARATOR = '#';

/** `{doc} › {heading}`, from the section list or, for a section that's gone, from the ref itself. */
export function sectionOf(ref: string, sections: SectionOut[]): { doc: string; heading: string } {
  const section = sections.find(({ id }) => id === ref);
  if (section) return section;
  const [doc, heading = ref] = ref.split(SECTION_ID_SEPARATOR);
  return { doc, heading };
}
