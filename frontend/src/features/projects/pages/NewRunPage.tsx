import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { PromptComposer } from '@/components/common/PromptComposer';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { COMPOSER_MAX_WIDTH } from '@/constants/layout';
import { SettingsRequiredNotice } from '@/features/settings/components/SettingsRequiredNotice';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import { GettingReady } from '@/features/start/components/GettingReady';
import { routes } from '@/routes/paths';
import type { Attachment } from '@/types/attachments';
import { useGetProjectQuery, useGetProjectRunsQuery } from '../api/projectsApi';
import { NEW_RUN_COPY, PROJECT_COPY } from '../constants';
import { nextRunNumber } from '../lib/newRunDefaults';

function LoadFailed({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="mx-auto w-full max-w-155 px-6 pt-12">
      <ErrorBanner
        message={PROJECT_COPY.loadFailed}
        action={
          <Button type="button" variant="outline" onClick={onRetry}>
            {PROJECT_COPY.retry}
          </Button>
        }
      />
    </div>
  );
}

/** New run (`/app/projects/:projectId/runs/new`). Keyed by project, so its start state never carries over. */
export default function NewRunPage() {
  const { projectId = '' } = useParams();
  return <NewRunContent key={projectId} projectId={projectId} />;
}

function NewRunContent({ projectId }: { projectId: string }) {
  const project = useGetProjectQuery(projectId);
  const runs = useGetProjectRunsQuery(projectId);
  const [text, setText] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [sent, setSent] = useState(false);
  const runBlock = useRunRequirement();

  const projectData = project.currentData;
  const runsData = runs.currentData;
  if ((project.isError && !projectData) || (runs.isError && !runsData)) {
    return <LoadFailed onRetry={() => { void project.refetch(); void runs.refetch(); }} />;
  }
  if (!projectData || !runsData) return <Skeleton className="m-9 h-40" />;

  const runNumber = nextRunNumber(runsData.runs);

  return (
    <>
      {sent ? (
        <GettingReady
          text={text}
          attachments={attachments}
          onBack={() => setSent(false)}
          existingRun={{ project: { id: projectId, name: projectData.name }, runNumberPreview: runNumber }}
        />
      ) : (
        <div className="flex min-h-full flex-col items-center justify-center overflow-x-clip px-6 pt-12 pb-[12vh]">
          <div className="flex w-full flex-col items-center" style={{ maxWidth: COMPOSER_MAX_WIDTH }}>
            <nav aria-label={NEW_RUN_COPY.breadcrumbLabel} className="flex max-w-full min-w-0 items-center gap-1.5 text-sm text-muted-foreground">
              <Link to={routes.project(projectId)} className="min-w-0 truncate hover:text-foreground" title={projectData.name}>
                {projectData.name}
              </Link>
              <span aria-hidden>/</span>
              <span aria-current="page" className="font-medium text-foreground">
                {NEW_RUN_COPY.crumb}
              </span>
            </nav>
            <h1 className="mt-2.5 text-center text-[36px] leading-[1.15] font-semibold tracking-[-0.035em] text-balance wrap-anywhere">
              {NEW_RUN_COPY.heading(projectData.name)}
            </h1>
            <p className="mt-2.5 max-w-130 text-center text-balance text-muted-foreground">
              {NEW_RUN_COPY.subheading(runNumber)}
            </p>
            <div className="mt-7 w-full">
              <SettingsRequiredNotice className="mb-3" reason={runBlock.reason} />
              <PromptComposer
                text={text}
                attachments={attachments}
                placeholders={NEW_RUN_COPY.placeholders}
                sendLabel={NEW_RUN_COPY.start(runNumber)}
                onTextChange={setText}
                onAddAttachment={(attachment) => setAttachments((current) => [...current, attachment])}
                onRemoveAttachment={(id) => setAttachments((current) => current.filter((attachment) => attachment.id !== id))}
                onSubmit={() => setSent(true)}
                disabled={runBlock.blocked}
              />
            </div>
          </div>
        </div>
      )}
    </>
  );
}
