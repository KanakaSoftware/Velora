import { BusyLabel } from '@/components/common/BusyLabel';
import { Skeleton } from '@/components/ui/skeleton';
import { DocumentCard } from './DocumentCard';

/** Stands in for a document while it loads, or while the first specs are written under `label`. */
export function DocumentSkeleton({ label }: { label?: string }) {
  return (
    <DocumentCard busy>
      {label && <BusyLabel className="mb-5 text-sm font-medium" label={label} />}
      <Skeleton className="h-9 w-1/2" />
      <Skeleton className="mt-9 h-6 w-1/3" />
      <Skeleton className="mt-4 h-4 w-full" />
      <Skeleton className="mt-2.5 h-4 w-full" />
      <Skeleton className="mt-2.5 h-4 w-2/3" />
    </DocumentCard>
  );
}
