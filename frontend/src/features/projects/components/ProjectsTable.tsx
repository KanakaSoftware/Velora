import { Link } from 'react-router-dom';
import { StatusChip } from '@/components/common/StatusChip';
import { cn } from '@/lib/utils';
import { routes } from '@/routes/paths';
import type { ProjectOut } from '@/types/api';
import { PROJECTS_COPY } from '../constants';
import { projectDue } from '../lib/projectDue';

const ROW_GRID = 'grid grid-cols-[minmax(220px,2fr)_120px_140px] items-center gap-4 px-4.5';

interface Props {
  projects: ProjectOut[];
}

/** Project · Status · Due; each row opens the project. */
export function ProjectsTable({ projects }: Props) {
  const { columns } = PROJECTS_COPY;
  return (
    <div className="mt-5 overflow-hidden rounded-card border bg-card">
      <div className={cn(ROW_GRID, 'border-b py-2.5 text-xs font-medium text-muted-foreground')}>
        <span>{columns.project}</span>
        <span>{columns.status}</span>
        <span>{columns.due}</span>
      </div>
      <ul>
        {projects.map((project) => {
          const due = projectDue(project);
          return (
            <li key={project.id} className="border-b last:border-b-0">
              <Link to={routes.project(project.id)} className={cn(ROW_GRID, 'py-3.5 hover:bg-muted/50')}>
                <span className="truncate font-semibold" title={project.name}>
                  {project.name}
                </span>
                <span>
                  <StatusChip status={project.status} />
                </span>
                <span className="text-sm text-muted-foreground">{due ?? PROJECTS_COPY.noDue}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
