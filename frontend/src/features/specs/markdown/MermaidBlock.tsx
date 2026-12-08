import { lazy, Suspense, useId, useState } from 'react';
import { Maximize2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { SPECS_COPY } from '../constants';
import { DiagramSvg } from './DiagramSvg';
import { useDiagram } from './useDiagram';

// Its own chunk with the zoom library, downloaded on the first expand.
const DiagramDialog = lazy(() => import('./DiagramDialog').then(({ DiagramDialog }) => ({ default: DiagramDialog })));

const DIAGRAM_ID_PREFIX = 'mermaid-';
/** Mermaid also uses the diagram id as a CSS selector, so `useId`'s punctuation is stripped. */
const INVALID_ID_CHARACTERS = /[^a-zA-Z0-9_-]/g;

interface Props {
  source: string;
}

/** One Mermaid diagram; shows its source while loading and, with an error note, when invalid. */
export function MermaidBlock({ source }: Props) {
  const id = DIAGRAM_ID_PREFIX + useId().replace(INVALID_ID_CHARACTERS, '');
  const diagram = useDiagram(id, source);
  const [expanded, setExpanded] = useState(false);
  // Stays mounted after the first open, so the close animation plays.
  const [dialogLoaded, setDialogLoaded] = useState(false);

  function expand() {
    setDialogLoaded(true);
    setExpanded(true);
  }

  if (diagram.status === 'rendered') {
    return (
      <div className="not-prose group relative my-6">
        <DiagramSvg className="flex justify-center" svg={diagram.svg} />
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={SPECS_COPY.expandDiagram}
          className="absolute top-0 right-0 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
          onClick={expand}
        >
          <Maximize2 />
        </Button>
        {dialogLoaded && (
          <Suspense fallback={null}>
            <DiagramDialog open={expanded} onOpenChange={setExpanded} id={id} source={source} />
          </Suspense>
        )}
      </div>
    );
  }
  return (
    <>
      <pre>
        <code className="language-mermaid">{source}</code>
      </pre>
      {diagram.status === 'failed' && <p className="text-sm text-danger-text">{SPECS_COPY.diagramFailed}</p>}
    </>
  );
}
