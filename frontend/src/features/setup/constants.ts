/** Setup copy and settings. */

import type { RunStatus } from '@/types/api';

export const SAVED_LABEL_MS = 2000;

/**
 * Statuses in which `PATCH /runs/{id}` returns 409, with the backend's `detail` as the reason.
 * A `created` run isn't here: its setup goes with the first message.
 */
export const SETUP_LOCKED_REASONS: Partial<Record<RunStatus, string>> = {
  qna_running: 'Pick my Brain is still working. Try again in a moment.',
  qna_waiting: 'Run is waiting for an answer.',
  generating_spec: 'Documents are being generated. Try again when they are ready.',
  generating_tasks: 'Task cards are being created. Try again when they are ready.',
  tasks_draft: "Save or discard the task list before changing the run's setup.",
};

export const SETUP_COPY = {
  title: (runNumber: number) => `Set up Run ${runNumber}`,
  aboutHeading: 'About this run',
  noteLabel: 'What this run is about',
  notePlaceholder: 'e.g. Adds saved payment methods',
  promptLabel: 'What you asked for',
  promptEmpty: 'No description was given.',
  sourcesHeading: 'What should we read?',
  sourcesHelper: 'Notes, documents or repositories.',
  add: 'Add',
  remove: 'Remove',
  empty: 'Nothing added yet. Add notes, a document or a repository.',
  descriptionRow: 'Your description',
  sentDescriptionRow: 'Your description and notes',
  whenHeading: 'When does it run?',
  startDate: 'Start date',
  endDate: 'End date',
  pickEnd: 'Pick an end date',
  advanced: 'Advanced',
  advancedSummary: 'Using the default spec template',
  specTemplate: 'Spec template',
  specTemplateDefault: 'Default',
  save: 'Save changes',
  saving: 'Saving…',
  saved: 'Saved',
  continue: 'Continue to Pick my Brain',
  starting: 'Starting…',
  saveFirst: 'Save your changes first',
  pickEndFirst: 'Pick an end date first',
  saveFailed: 'Could not save your changes.',
  startFailed: 'Could not start this run. Please try again.',
  retry: 'Retry',
} as const;
