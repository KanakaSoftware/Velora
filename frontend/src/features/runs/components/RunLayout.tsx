import { useEffect } from 'react';
import { Navigate, Outlet, useMatch, useParams } from 'react-router-dom';
import { toast } from 'sonner';
import { RunStepper } from '@/components/common/RunStepper';
import { AreaHeader } from '@/components/layout/AreaHeader';
import { Skeleton } from '@/components/ui/skeleton';
import { useGetProjectQuery } from '@/features/projects/api/projectsApi';
import { ROUTE_PATTERNS, routes } from '@/routes/paths';
import { RUN_STAGES, type DocumentsOut, type RunStage } from '@/types/api';
import { useGetDocumentsQuery } from '../api/documentsApi';
import { useGetRunQuery } from '../api/runsApi';
import { RUN_COPY } from '../constants';
import { useRunStatus } from '../hooks/useRunStatus';
import { runStages } from '../lib/runStages';
import type { RunOutletContext } from '../hooks/useRunOutlet';

const LOAD_FAILED_TOAST_ID = 'run-load-failed';

function isRunStage(value: string | undefined): value is RunStage {
  return RUN_STAGES.some((stage) => stage === value);
}

/** The highest `latest_version` across the run's documents, shown on a done Specs stage. */
function specVersion(documents: DocumentsOut | undefined): number | undefined {
  if (!documents?.documents.length) return undefined;
  return Math.max(...documents.documents.map((document) => document.latest_version));
}

function RunLoadFailed() {
  useEffect(() => {
    // The id keeps StrictMode's second effect from showing a second toast.
    toast.error(RUN_COPY.loadFailed, { id: LOAD_FAILED_TOAST_ID });
  }, []);
  return <Navigate to={routes.projects()} replace />;
}

function RunHeaderSkeleton() {
  return (
    <AreaHeader crumbs={[{ label: RUN_COPY.projectsCrumb, to: routes.projects() }]}>
      <Skeleton className="mx-auto mb-3 h-12 w-full" />
    </AreaHeader>
  );
}

/** Run workspace: breadcrumbs, the stepper and the open stage. */
export function RunLayout() {
  const { projectId = '', runId = '' } = useParams();
  const project = useGetProjectQuery(projectId);
  const run = useGetRunQuery(runId);
  const documents = useGetDocumentsQuery(runId);
  useRunStatus(runId);
  const stageParam = useMatch(`${ROUTE_PATTERNS.run}/:stage/*`)?.params.stage;
  // `currentData` is empty while a different run or project loads, so a stale run is never shown or redirected from.
  const projectData = project.currentData;
  const runData = run.currentData;

  // A failed background refetch keeps the loaded run; only a run that never loaded counts as a failure.
  const failed = (project.isError && !projectData) || (run.isError && !runData);
  if (failed || (runData && runData.project_id !== projectId)) return <RunLoadFailed />;
  if (!projectData || !runData) return <RunHeaderSkeleton />;

  const stages = runStages(runData, specVersion(documents.currentData));
  const context: RunOutletContext = { project: projectData, run: runData, stages };
  const stepperStages = stages.map((view) => ({ ...view, to: routes.runStage(projectId, runId, view.stage) }));

  return (
    <>
      <AreaHeader
        crumbs={[
          { label: RUN_COPY.projectsCrumb, to: routes.projects() },
          { label: projectData.name, to: routes.project(projectId), shrinks: true },
          { label: RUN_COPY.runLabel(runData.run_number) },
        ]}
      >
        <RunStepper stages={stepperStages} activeStage={isRunStage(stageParam) ? stageParam : undefined} />
      </AreaHeader>
      <Outlet context={context} />
    </>
  );
}
