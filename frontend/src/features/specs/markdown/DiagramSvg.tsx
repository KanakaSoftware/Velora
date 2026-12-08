import { memo } from 'react';

interface Props {
  svg: string;
  className?: string;
}

/**
 * Mermaid SVG markup, sanitized by `securityLevel: 'strict'`. Memoized because React resets `innerHTML` whenever
 * the `dangerouslySetInnerHTML` object changes, which would replace the SVG on every parent render.
 */
export const DiagramSvg = memo(function DiagramSvg({ svg, className }: Props) {
  return <div className={className} dangerouslySetInnerHTML={{ __html: svg }} />;
});
