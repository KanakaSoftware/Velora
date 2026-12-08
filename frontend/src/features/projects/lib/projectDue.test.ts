import type { LatestRun, ProjectOut } from '@/types/api';
import { projectDue } from './projectDue';

function project(latestRun: LatestRun | null): ProjectOut {
  return {
    id: 'p',
    name: 'P',
    description: null,
    status: 'in_progress',
    run_count: latestRun ? 1 : 0,
    latest_run: latestRun,
    created_at: '',
    updated_at: '',
  };
}

function latestRun(dateLine: string): LatestRun {
  return { run_id: 'r', run_number: 1, status: 'qna_waiting', steps: [], date_line: dateLine };
}

describe('projectDue', () => {
  it('is null for a project with no runs', () => {
    expect(projectDue(project(null))).toBeNull();
  });

  it('capitalises the backend date line', () => {
    expect(projectDue(project(latestRun('due 11-30')))).toBe('Due 11-30');
    expect(projectDue(project(latestRun('not started')))).toBe('Not started');
  });

  it('is null for an empty date line', () => {
    expect(projectDue(project(latestRun('')))).toBeNull();
  });
});
