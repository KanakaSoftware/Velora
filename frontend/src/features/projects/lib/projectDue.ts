import type { ProjectOut } from '@/types/api';

/** The Due column: the backend's `date_line` for the latest run, e.g. `Due 11-30`; `null` with no runs. */
export function projectDue(project: ProjectOut): string | null {
  const line = project.latest_run?.date_line;
  if (!line) return null;
  return line.charAt(0).toUpperCase() + line.slice(1);
}
