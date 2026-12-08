import type { CSSProperties } from 'react';
import Markdown from 'react-markdown';
import { SPEC_HEADING_SCROLL_MARGIN, SPEC_TABLE_CELL_MIN_WIDTH } from '@/constants/layout';
import { MARKDOWN_COMPONENTS, REHYPE_PLUGINS, REMARK_PLUGINS } from './markdownConfig';
import { PROSE_CLASSES } from './proseClasses';
import { useHashScroll } from './useHashScroll';

const ARTICLE_STYLE = {
  '--spec-heading-scroll-margin': SPEC_HEADING_SCROLL_MARGIN,
  '--spec-table-cell-min-width': SPEC_TABLE_CELL_MIN_WIDTH,
} as CSSProperties;

interface Props {
  markdown: string;
}

/** One generated spec document; the only `<Markdown>` usage. */
export function SpecMarkdown({ markdown }: Props) {
  useHashScroll();
  return (
    <article className={PROSE_CLASSES} style={ARTICLE_STYLE}>
      <Markdown remarkPlugins={REMARK_PLUGINS} rehypePlugins={REHYPE_PLUGINS} components={MARKDOWN_COMPONENTS}>
        {markdown}
      </Markdown>
    </article>
  );
}
