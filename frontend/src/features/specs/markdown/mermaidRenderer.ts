import type { Mermaid, MermaidConfig } from 'mermaid';
import { referencesEnclosingComposite } from './mermaidHazards';

const HANGING_DIAGRAM_ERROR = 'Diagram skipped: a composite state referenced from inside itself hangs Mermaid';

// `suppressErrorRendering`: a failed render throws without leaving Mermaid's error SVG in `document.body`.
const MERMAID_CONFIG: MermaidConfig = {
  startOnLoad: false,
  securityLevel: 'strict',
  theme: 'neutral',
  suppressErrorRendering: true,
};

let mermaidLoad: Promise<Mermaid> | undefined;

/** Loads and configures Mermaid once, as its own chunk; a failed load is retried by the next call. */
function loadMermaid() {
  mermaidLoad ??= import('mermaid')
    .then(({ default: mermaid }) => {
      mermaid.initialize(MERMAID_CONFIG);
      return mermaid;
    })
    .catch((error: unknown) => {
      mermaidLoad = undefined;
      throw error;
    });
  return mermaidLoad;
}

/** SVG markup for `source`; rejects when the diagram is invalid or would hang. `id` must be unique on the page. */
export async function renderDiagram(id: string, source: string) {
  const mermaid = await loadMermaid();
  await mermaid.parse(source);
  if (referencesEnclosingComposite(source)) throw new Error(HANGING_DIAGRAM_ERROR);
  const { svg } = await mermaid.render(id, source);
  return svg;
}
