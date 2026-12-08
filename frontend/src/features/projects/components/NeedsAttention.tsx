import { Link } from 'react-router-dom';
import { routes } from '@/routes/paths';
import type { NeedsAttentionItem } from '@/types/api';
import { NEEDS_ATTENTION_LIMIT, PROJECTS_COPY } from '../constants';

interface Props {
  items: NeedsAttentionItem[];
}

/**
 * The first few runs that need the user. Each card opens the run, whose redirect lands on the
 * stage that needs attention, so failed, waiting and draft runs need no mapping here.
 */
export function NeedsAttention({ items }: Props) {
  if (items.length === 0) return null;
  return (
    <section className="mt-6">
      <h2 className="text-sm font-semibold">{PROJECTS_COPY.needsAttention}</h2>
      <ul className="mt-2.5 grid grid-cols-3 gap-3">
        {items.slice(0, NEEDS_ATTENTION_LIMIT).map((item) => (
          <li key={item.run_id} className="min-w-0">
            <Link
              to={routes.run(item.project_id, item.run_id)}
              className="block h-full rounded-banner border bg-card p-3.5 hover:border-primary"
            >
              <p className="truncate font-semibold" title={item.project_name}>
                {item.project_name}
              </p>
              <p className="text-sm wrap-anywhere text-muted-foreground">{item.text}</p>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
