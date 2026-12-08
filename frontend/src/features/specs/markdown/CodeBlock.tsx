import type { ComponentProps } from 'react';
import type { ExtraProps } from 'react-markdown';
import { MermaidBlock } from './MermaidBlock';

const MERMAID_LANGUAGE_CLASS = 'language-mermaid';

type Props = ComponentProps<'pre'> & ExtraProps;

/** Source of a fenced Mermaid block, or `undefined` for any other `pre`. */
function mermaidSource(node: Props['node']) {
  const code = node?.children[0];
  if (code?.type !== 'element' || code.tagName !== 'code') return undefined;
  const classes = code.properties.className;
  if (!Array.isArray(classes) || !classes.includes(MERMAID_LANGUAGE_CLASS)) return undefined;
  return code.children
    .map((child) => (child.type === 'text' ? child.value : ''))
    .join('')
    .trimEnd();
}

/** `pre` override: Mermaid blocks become diagrams, other code blocks render as usual. */
export function CodeBlock({ node, ...props }: Props) {
  const source = mermaidSource(node);
  if (source === undefined) return <pre {...props} />;
  // Keyed by source, so a changed diagram starts again from loading instead of showing the old SVG.
  return <MermaidBlock key={source} source={source} />;
}
