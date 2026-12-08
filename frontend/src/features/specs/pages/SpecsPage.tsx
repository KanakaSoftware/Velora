import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BusyLabel } from '@/components/common/BusyLabel';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { SidePanelPortal } from '@/components/layout/SidePanelSlot';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { CONTENT_MAX_WIDTH } from '@/constants/layout';
import { useGetDocumentsQuery } from '@/features/runs/api/documentsApi';
import { useGetMessagesQuery } from '@/features/runs/api/messagesApi';
import { runsApi } from '@/features/runs/api/runsApi';
import { ErrorEntryBanner } from '@/features/runs/components/ErrorEntryBanner';
import { useRunOutlet } from '@/features/runs/hooks/useRunOutlet';
import { latestError } from '@/features/runs/lib/latestError';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import { formatTimestamp } from '@/lib/dates';
import { QUERY_KEYS } from '@/routes/paths';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { closeChatPanel, openChatPanel } from '@/store/uiSlice';
import type { RunStatus } from '@/types/api';
import { DocumentSkeleton } from '../components/DocumentSkeleton';
import { DocumentView } from '../components/DocumentView';
import { DownloadMenu } from '../components/DownloadMenu';
import { FileTabs } from '../components/FileTabs';
import { SpecChangesPanel } from '../components/SpecChangesPanel';
import { SpecsHeader } from '../components/SpecsHeader';
import { SPECS_COPY } from '../constants';
import { useContinueToDelivery } from '../hooks/useContinueToDelivery';
import { useSpecsDownload } from '../hooks/useSpecsDownload';
import { requestChangesBlockedReason } from '../lib/composerMode';
import { generatedAt, specsZipName, writingLabel } from '../lib/specsFiles';

/** Statuses of a feedback round or spec generation, and a failed run: Continue to Delivery waits. */
const CONTINUE_BLOCKED_STATUSES: readonly RunStatus[] = ['qna_running', 'qna_waiting', 'generating_spec', 'failed'];

/** Why Continue is disabled: the settings block (none while they load), else the wait for specs unless the run failed. */
function continueHintFor(blocked: boolean, blockReason: string | null, failed: boolean): string | undefined {
  if (blocked) return blockReason ?? undefined;
  return failed ? undefined : SPECS_COPY.waitForSpecs;
}

/** Specs (`…/specs?file=`): the run's documents, downloads and the Spec changes panel. */
export default function SpecsPage() {
  const { project, run, stages } = useRunOutlet();
  const dispatch = useAppDispatch();
  const chatPanelOpen = useAppSelector((state) => state.ui.chatPanelOpen);
  const runStatus = runsApi.endpoints.getRunStatus.useQueryState(run.run_id).data;
  const status = runStatus?.status ?? run.status;
  const documentsQuery = useGetDocumentsQuery(run.run_id);
  const documents = documentsQuery.currentData?.documents ?? [];
  const [searchParams, setSearchParams] = useSearchParams();
  const selected = documents.find(({ doc }) => doc === searchParams.get(QUERY_KEYS.file)) ?? documents[0];
  const zipName = specsZipName(project.name, run.run_number);
  const { downloadAll, downloadFile } = useSpecsDownload(run.run_id, documents, zipName);
  const { continueToDelivery, starting, wouldGenerate } = useContinueToDelivery(run, status);
  const runBlock = useRunRequirement();
  const continueBlocked = wouldGenerate && runBlock.blocked;
  const generated = generatedAt(documents);
  const failed = stages.find(({ stage }) => stage === 'specs')?.failed ?? false;
  const messages = useGetMessagesQuery(run.run_id).currentData?.messages ?? [];
  const failure = failed ? latestError(messages) : null;
  const isGeneratingSpec = status === 'generating_spec';
  const writing = writingLabel(runStatus?.active_agent ?? null, documents);

  // The panel is closed whenever Specs opens, including for another run.
  useEffect(() => () => void dispatch(closeChatPanel()), [dispatch, run.run_id]);

  function selectFile(doc: string) {
    setSearchParams((params) => {
      params.set(QUERY_KEYS.file, doc);
      return params;
    });
  }

  function renderDocument() {
    if (selected) return <DocumentView key={selected.doc} runId={run.run_id} doc={selected.doc} />;
    if (isGeneratingSpec) return <DocumentSkeleton label={writing} />;
    if (documentsQuery.isError && !documentsQuery.isFetching) {
      return (
        <ErrorBanner
          className="mt-6"
          message={SPECS_COPY.documentFailed}
          action={
            <Button type="button" variant="outline" onClick={() => void documentsQuery.refetch()}>
              {SPECS_COPY.retry}
            </Button>
          }
        />
      );
    }
    return documentsQuery.currentData ? null : <DocumentSkeleton />;
  }

  return (
    <div className="mx-auto w-full px-9 pt-10 pb-12" style={{ maxWidth: CONTENT_MAX_WIDTH }}>
      <SpecsHeader
        subtitle={generated && SPECS_COPY.generated(formatTimestamp(generated))}
        download={
          <DownloadMenu
            documents={documents}
            zipName={zipName}
            onDownloadAll={() => void downloadAll()}
            onDownloadFile={(document) => void downloadFile(document)}
          />
        }
        showRequestChanges={!chatPanelOpen}
        requestChangesBlockedReason={requestChangesBlockedReason(status, messages)}
        onRequestChanges={() => dispatch(openChatPanel())}
        canContinue={!CONTINUE_BLOCKED_STATUSES.includes(status) && !continueBlocked}
        continueHint={continueHintFor(continueBlocked, runBlock.reason, failed)}
        starting={starting}
        onContinue={() => void continueToDelivery()}
      />
      {failure && <ErrorEntryBanner className="mt-6" entry={failure} />}
      {run.specs_changed_since_tasks && (
        <Alert className="mt-6 rounded-banner border-warn/40 bg-warn-soft">
          <AlertDescription className="text-warn-soft-foreground">{SPECS_COPY.specsChanged}</AlertDescription>
        </Alert>
      )}
      {selected && (
        <FileTabs
          documents={documents}
          selected={selected.doc}
          activeDoc={isGeneratingSpec ? (runStatus?.active_agent ?? undefined) : undefined}
          onSelect={selectFile}
        />
      )}
      {selected && isGeneratingSpec && <BusyLabel className="mt-4 text-sm font-medium" label={writing} />}
      {renderDocument()}
      {chatPanelOpen && (
        <SidePanelPortal>
          <SpecChangesPanel key={run.run_id} runId={run.run_id} status={status} onClose={() => dispatch(closeChatPanel())} />
        </SidePanelPortal>
      )}
    </div>
  );
}
