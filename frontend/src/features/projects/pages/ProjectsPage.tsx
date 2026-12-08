import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { SkeletonRows } from '@/components/common/SkeletonRows';
import { useDatabaseReady } from '@/features/settings/hooks/useDatabaseReady';
import { routes } from '@/routes/paths';
import { useGetProjectsQuery } from '../api/projectsApi';
import { NeedsAttention } from '../components/NeedsAttention';
import { ProjectsTable } from '../components/ProjectsTable';
import { PROJECTS_COPY, SKELETON_ROWS } from '../constants';

function StartRow() {
  return (
    <Link
      to={routes.home()}
      aria-label={PROJECTS_COPY.startLabel}
      className="mt-5.5 flex h-13.5 items-center gap-3 rounded-composer border bg-card pr-2.25 pl-4.5 shadow-card hover:border-primary"
    >
      <span className="flex-1 text-muted-foreground">{PROJECTS_COPY.startPrompt}</span>
      <span className="text-sm text-muted-foreground">{PROJECTS_COPY.startHint}</span>
      <span className="grid size-9 place-items-center rounded-full bg-primary text-primary-foreground">
        <ArrowRight className="size-4" />
      </span>
    </Link>
  );
}

function ProjectsBody() {
  const databaseReady = useDatabaseReady();
  // In setup mode the list would only answer 503.
  const { data, isLoading, isError, refetch } = useGetProjectsQuery(undefined, { skip: databaseReady !== true });
  if (databaseReady === false) return <p className="mt-4 text-muted-foreground">{PROJECTS_COPY.empty}</p>;
  if (databaseReady === undefined || isLoading) {
    return (
      <div className="mt-5 flex flex-col gap-2" aria-busy>
        <SkeletonRows count={SKELETON_ROWS} rowClassName="h-12 w-full" />
      </div>
    );
  }
  if (isError || !data) {
    return (
      <ErrorBanner
        className="mt-5"
        message={PROJECTS_COPY.loadFailed}
        action={
          <Button type="button" variant="outline" onClick={() => void refetch()}>
            {PROJECTS_COPY.retry}
          </Button>
        }
      />
    );
  }
  if (data.projects.length === 0) return <p className="mt-4 text-muted-foreground">{PROJECTS_COPY.empty}</p>;
  return (
    <>
      <NeedsAttention items={data.needs_attention} />
      <ProjectsTable projects={data.projects} />
    </>
  );
}

/** The Projects list (`/app/projects`). */
export default function ProjectsPage() {
  return (
    <div className="px-9 pt-8 pb-12">
      <h1 className="text-3xl font-semibold tracking-tight">{PROJECTS_COPY.title}</h1>
      <StartRow />
      <ProjectsBody />
    </div>
  );
}
