import { ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { QUERY_KEYS, routes } from '@/routes/paths';
import type { SectionOut, TaskOut } from '@/types/api';
import { DELIVERY_COPY } from '../constants';
import { sectionOf } from '../lib/specRefs';
import { SubHeading } from './DrawerParts';

interface Props {
  task: TaskOut;
  sections: SectionOut[];
  projectId: string;
  runId: string;
}

/** The spec sections an item implements, each linking to its document. */
export function DrawerSpecContext({ task, sections, projectId, runId }: Props) {
  if (task.spec_refs.length === 0) return null;
  return (
    <>
      <SubHeading>{DELIVERY_COPY.specContext}</SubHeading>
      {task.stale && <p className="mt-1.5 text-xs text-warn-text">{DELIVERY_COPY.staleSections}</p>}
      <ul className="mt-1.5 flex flex-col gap-2">
        {task.spec_refs.map((ref) => {
          const { doc, heading } = sectionOf(ref, sections);
          return (
            <li key={ref} className="grid grid-cols-[3px_minmax(0,1fr)] gap-3 py-2.5">
              <span className={cn('rounded-xs', task.stale ? 'bg-warn' : 'bg-primary')} />
              <div>
                <Link
                  to={`${routes.runStage(projectId, runId, 'specs')}?${QUERY_KEYS.file}=${encodeURIComponent(doc)}`}
                  className="inline-flex items-center gap-1 font-mono text-xs font-medium text-primary"
                >
                  {DELIVERY_COPY.sectionLabel(doc, heading)}
                  <ArrowUpRight aria-hidden className="size-3.5 shrink-0" />
                </Link>
              </div>
            </li>
          );
        })}
      </ul>
    </>
  );
}
