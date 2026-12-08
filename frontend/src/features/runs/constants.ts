import type { NotSavedReason, QuestionKindDetail, RunStage, RunStatus } from '@/types/api';

export const STATUS_POLL_MS = 2000;
export const POLLED_STATUSES: readonly RunStatus[] = ['qna_running', 'generating_spec', 'generating_tasks'];

/** Stepper meta lines. */
export const STAGE_META = {
  setupCurrent: 'Add what we should read',
  done: 'Done',
  failed: 'Failed',
  waitingForAnswer: 'Waiting for your answer',
  readingAnswer: 'Reading your answer…',
  writingSpecs: 'Writing the specs…',
  questionAboutChange: 'A question about your change',
  updatingSpecs: 'Updating the specs…',
  readyForReview: 'Ready for your review',
  specVersion: (version: number) => `v${version}`,
  creatingItems: 'Creating items…',
} as const;

/** Run workspace copy. */
export const RUN_COPY = {
  projectsCrumb: 'Projects',
  runLabel: (runNumber: number) => `Run ${runNumber}`,
  loadFailed: 'Could not open that run.',
} as const;

/** The reply a check turn's accept button sends; the backend reads it as accepting the checked value */
export const ACCEPT_REPLY = 'Yes';

/** The reply the final check's No button sends after feedback; the backend drops the round */
export const DECLINE_REPLY = 'No';

/** Button labels of the Yes/No check before the documents are generated (first round) or regenerated (after feedback). */
export const FINAL_CHECK_COPY = {
  generate: 'Yes, generate',
  regenerate: 'Yes, regenerate',
  change: 'Change something',
  decline: 'No',
} as const;

export type CheckTurnKind = Exclude<QuestionKindDetail, 'question'>;

/** Button labels of a check turn: accept sends `ACCEPT_REPLY`, change lets the user type another value. */
export const CHECK_TURN_COPY: Record<CheckTurnKind, { accept: (value: string) => string; change: string }> = {
  permission: { accept: () => 'Yes, go with it', change: 'Change it' },
  confirm_value: { accept: () => 'Keep it', change: 'Pick another' },
  conflict: { accept: (value) => `Keep ${value}`, change: 'Pick the other' },
};

/** Notes under an answer */
export const ANSWER_NOTES_COPY = {
  assumptionConfirmed: (value: string) => `Assumed, confirmed: ${value}`,
  outOfScope: (topic: string) => `Out of scope (for now): ${topic}`,
  notSaved: {
    question: 'You asked a question, so we asked again',
    conflict: 'Clashed with an earlier answer',
    awaiting_permission: 'We suggested a value for you to confirm',
    declined: 'You said no',
    invalid: "Didn't fit the question, so we asked again",
    unclear: 'We checked this value with you',
  } satisfies Record<NotSavedReason, string>,
} as const;

/** Tooltips on locked stepper columns. */
export const STAGE_LOCK_REASONS: Partial<Record<RunStage, string>> = {
  questions: 'Add what we should read and continue first',
  specs: 'Answer the remaining questions first',
  delivery: 'Review the specs and continue first',
};
