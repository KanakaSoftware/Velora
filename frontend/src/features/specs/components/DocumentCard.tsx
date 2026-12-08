import type { ReactNode } from 'react';
import { SPEC_DOCUMENT_MAX_WIDTH } from '@/constants/layout';

/** The card a spec document is read in, with its text column at `SPEC_DOCUMENT_MAX_WIDTH`. */
export function DocumentCard({ children, busy = false }: { children: ReactNode; busy?: boolean }) {
  return (
    <div className="mt-4 rounded-card border bg-card px-6 pt-14 pb-16 shadow-card" aria-busy={busy}>
      <div className="mx-auto" style={{ maxWidth: SPEC_DOCUMENT_MAX_WIDTH }}>
        {children}
      </div>
    </div>
  );
}
