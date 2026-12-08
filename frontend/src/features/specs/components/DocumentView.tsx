import { CONFLICT_STATUS, errorDetail, NOT_FOUND_STATUS } from '@/api/errorDetail';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { useGetDocumentQuery } from '@/features/runs/api/documentsApi';
import { SPECS_COPY } from '../constants';
import { SpecMarkdown } from '../markdown/SpecMarkdown';
import { DocumentCard } from './DocumentCard';
import { DocumentSkeleton } from './DocumentSkeleton';

interface Props {
  runId: string;
  /** Registry name, e.g. `hld`. */
  doc: string;
}

/** The latest version of one spec document, rendered from Markdown. */
export function DocumentView({ runId, doc }: Props) {
  const { currentData: markdown, error, isError, isFetching, refetch } = useGetDocumentQuery({ runId, doc });

  if (markdown !== undefined) {
    return (
      <DocumentCard>
        <SpecMarkdown markdown={markdown} />
      </DocumentCard>
    );
  }
  if (isError && !isFetching) {
    return (
      <ErrorBanner
        className="mt-4"
        // A 409 or 404 says why: the storage key can't be read, or the file is in an old storage.
        message={errorDetail(error, CONFLICT_STATUS) ?? errorDetail(error, NOT_FOUND_STATUS) ?? SPECS_COPY.documentFailed}
        action={
          <Button type="button" variant="outline" onClick={() => void refetch()}>
            {SPECS_COPY.retry}
          </Button>
        }
      />
    );
  }
  return <DocumentSkeleton />;
}
