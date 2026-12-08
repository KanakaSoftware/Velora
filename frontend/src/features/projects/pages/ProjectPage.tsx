import { Link, useParams } from 'react-router-dom';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { SkeletonRows } from '@/components/common/SkeletonRows';
import { Skeleton } from '@/components/ui/skeleton';
import { CONTENT_MAX_WIDTH } from '@/constants/layout';
import { routes } from '@/routes/paths';
import { useGetProjectQuery, useGetProjectRunsQuery } from '../api/projectsApi';
import { ProjectNameHeader } from '../components/ProjectNameHeader';
import { RunCard } from '../components/RunCard';
import { PROJECT_COPY, SKELETON_ROWS } from '../constants';

function RetryButton({ onClick }: { onClick: () => void }) {
  return (
    <Button type="button" variant="outline" onClick={onClick}>
      {PROJECT_COPY.retry}
    </Button>
  );
}

function RunList({ projectId }: { projectId: string }) {
  const { data, isLoading, isError, refetch } = useGetProjectRunsQuery(projectId);
  if (isLoading) {
    return (
      <div className="flex flex-col gap-2.5" aria-busy>
        <SkeletonRows count={SKELETON_ROWS} rowClassName="h-20 w-full" />
      </div>
    );
  }
  if (isError || !data) {
    return <ErrorBanner message={PROJECT_COPY.runsLoadFailed} action={<RetryButton onClick={() => void refetch()} />} />;
  }
  if (data.runs.length === 0) {
    return (
      <div className="flex items-center gap-3">
        <p className="text-muted-foreground">{PROJECT_COPY.noRuns}</p>
        <Button asChild variant="outline">
          <Link to={routes.newRun(projectId)}>{PROJECT_COPY.newRun}</Link>
        </Button>
      </div>
    );
  }
  const newestFirst = [...data.runs].sort((a, b) => b.run_number - a.run_number);
  return (
    <ul className="flex flex-col gap-2.5">
      {newestFirst.map((run) => (
        <li key={run.run_id}>
          <RunCard run={run} />
        </li>
      ))}
    </ul>
  );
}

/** The Project page (`/app/projects/:projectId`). */
export default function ProjectPage() {
  const { projectId = '' } = useParams();
  const project = useGetProjectQuery(projectId);

  return (
    <div className="mx-auto w-full px-9 pt-10 pb-12" style={{ maxWidth: CONTENT_MAX_WIDTH }}>
      {project.isError && !project.currentData ? (
        <ErrorBanner message={PROJECT_COPY.loadFailed} action={<RetryButton onClick={() => void project.refetch()} />} />
      ) : project.currentData ? (
        <ProjectNameHeader key={project.currentData.id} project={project.currentData} />
      ) : (
        <Skeleton className="h-12 w-full" />
      )}
      <h2 className="mt-8 mb-3 text-base font-semibold">{PROJECT_COPY.runs}</h2>
      <RunList projectId={projectId} />
    </div>
  );
}
