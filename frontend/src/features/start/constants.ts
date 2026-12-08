import type { Attachment } from '@/types/attachments';

/** Start-a-project settings and copy. */

export const PROGRESS_STEP_MS = 1000;
export const PROJECT_NAME_MAX_LENGTH = 200;
export const NOTE_MAX_LENGTH = 200;
/** Ends a run note cut from a longer first line. */
export const NOTE_ELLIPSIS = '…';
/** Hours one story point means: the backend's default for a new run, and the most it takes. */
export const DEFAULT_HOURS_PER_POINT = 8;
export const MAX_HOURS_PER_POINT = 40;

/** The run's hours-per-point field, shared by Start and Setup. */
export const HOURS_PER_POINT_COPY = {
  /** The input's accessible name, whichever visible label sits next to it. */
  name: 'Hours per story point',
  label: 'One story point is',
  /** The Timeline's row label, which reads with the input as "1 story point [8] hours". */
  rowLabel: '1 story point',
  unit: 'hours',
  error: `Use more than 0 and at most ${MAX_HOURS_PER_POINT} hours.`,
  summary: (hours: string) => `${hours} hours per story point`,
} as const;

/** Fixed copy, unlike the sample data elsewhere. */
export const EXAMPLES = [
  {
    label: 'Quick product discovery',
    text: 'Help buyers find products fast with instant search suggestions, filters and recently viewed items. Guest browsing stays available.',
  },
  {
    label: 'Partner self-serve onboarding',
    text: 'Let resellers sign up, verify their business and upload their catalogue without help from our team.',
  },
  {
    label: 'Fix duplicate order emails',
    text: 'Some buyers get two confirmation emails for one order. Find out why and stop it.',
  },
] as const;

export const START_COPY = {
  heading: 'What are you building?',
  subheading:
    "Describe it in your own words, or start from notes, a document or your code. We'll ask what's missing and write the spec.",
  examplesLabel: 'Try an example',
  back: 'Back',
  namePlaceholder: 'Project name',
  nameRenamable: 'You can rename it any time',
  // Why Start the run is disabled, shown as its tooltip.
  nameFirst: 'Name the project first',
  pickEndFirst: 'Pick an end date first',
  startRun: 'Start the run',
  rename: 'Rename',
  runTitle: (project: string, runNumber?: number) => (runNumber === undefined ? project : `${project} · Run ${runNumber}`),
  noDescription: 'Starting from your files.',
  gettingReady: 'Getting it ready',
  leaveHint: 'You can leave this page and come back any time.',
  steps: {
    description: 'Read your description',
    noDescription: 'Set up the project',
    repo: (name: string) => `Looking through ${name}`,
    notes: 'Read meeting notes',
    doc: (fileName: string) => `Read ${fileName}`,
    question: 'Preparing your first question',
  },
  result: {
    questionReady: 'Your first question is ready',
    questionReadyHint: 'We ask one question at a time and use each answer to shape the next.',
    startAnswering: 'Start answering',
    specsReady: 'We have what we need to write the specs',
    goToSpecs: 'Go to Specs',
    editSources: 'Edit sources',
    failed: 'Could not start your project. Please try again.',
    retry: 'Retry',
  },
  timeline: {
    label: 'Timeline',
    start: 'Start date',
    end: 'End date',
    pickEnd: 'Pick an end date',
  },
} as const;

/** Router state that carries unsent sources to Setup after a 422. */
export interface EditSourcesState {
  text: string;
  attachments: Attachment[];
}
