/** Projects list and Project page settings and copy. */

export const NEEDS_ATTENTION_LIMIT = 3;
export const SKELETON_ROWS = 4;
export const PROJECT_NAME_MAX_LENGTH = 200;

export const PROJECTS_COPY = {
  title: 'Projects',
  startPrompt: 'What are you building next?',
  startHint: 'Start from notes, an FRD or a repo',
  startLabel: 'Start a new project',
  needsAttention: 'Needs attention',
  empty: 'No projects yet.',
  loadFailed: 'Could not load your projects.',
  retry: 'Retry',
  columns: { project: 'Project', status: 'Status', due: 'Due' },
  noDue: '—',
} as const;

/** New run copy. */
export const NEW_RUN_COPY = {
  crumb: 'New run',
  breadcrumbLabel: 'breadcrumb',
  heading: (project: string) => `What's changed in ${project}?`,
  subheading: (runNumber: number) =>
    `Run ${runNumber} starts fresh. Describe what's new and add any notes, documents or code.`,
  start: (runNumber: number) => `Start Run ${runNumber}`,
  placeholders: [
    "What's new since the last run? A sentence is enough…",
    'Paste notes from the latest call…',
    'Drop an updated FRD onto this box…',
    'Add a repository if the scope grew…',
  ],
} as const;

export const PROJECT_COPY = {
  editName: 'Edit project name',
  save: 'Save',
  nameLabel: 'Project name',
  nameRequired: 'Enter a project name.',
  renameFailed: 'Could not rename the project.',
  deleteProject: 'Delete project',
  deleteTitle: (project: string) => `Delete ${project}?`,
  deleteText: 'Its runs, specs and tasks will no longer be shown.',
  deleteConfirm: 'Delete',
  cancel: 'Cancel',
  deleted: 'Project deleted.',
  deleteFailed: 'Could not delete the project.',
  newRun: 'New run',
  runs: 'Runs',
  noRuns: 'No runs yet.',
  noNote: 'No description yet',
  questionWaiting: 'Question waiting',
  delivered: 'Delivered',
  loadFailed: 'Could not load this project.',
  runsLoadFailed: 'Could not load the runs.',
  retry: 'Retry',
} as const;
