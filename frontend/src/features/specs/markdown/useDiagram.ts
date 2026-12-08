import { useEffect, useState } from 'react';
import { renderDiagram } from './mermaidRenderer';

export type DiagramState = { status: 'loading' } | { status: 'rendered'; svg: string } | { status: 'failed' };

/** Renders `source` as the SVG `id`; a result that arrives after unmount or a new source is dropped. */
export function useDiagram(id: string, source: string) {
  const [diagram, setDiagram] = useState<DiagramState>({ status: 'loading' });

  useEffect(() => {
    let cancelled = false;
    renderDiagram(id, source)
      .then((svg) => !cancelled && setDiagram({ status: 'rendered', svg }))
      .catch(() => !cancelled && setDiagram({ status: 'failed' }));
    return () => {
      cancelled = true;
    };
  }, [id, source]);

  return diagram;
}
