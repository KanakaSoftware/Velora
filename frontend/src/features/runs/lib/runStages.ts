import { RUN_STAGES, type RunOut, type RunStage, type StageState, type StepKey } from '@/types/api';
import { STAGE_LOCK_REASONS, STAGE_META } from '../constants';

export interface RunStageView {
  stage: RunStage;
  state: StageState;
  meta: string;
  /** The meta reads "Failed" and is shown in `danger-text`. */
  failed: boolean;
  /** Tooltip of a locked column, or `null` when the stage can be opened. */
  lockReason: string | null;
}

type StageResult = Pick<RunStageView, 'state' | 'meta' | 'failed'>;

/** Questions asked in a feedback round belong to Specs. */
const FIRST_FEEDBACK_STAGE_NO = 2;

const TODO: StageResult = { state: 'todo', meta: '', failed: false };
const FAILED: StageResult = { state: 'current', meta: STAGE_META.failed, failed: true };

function result(state: StageState, meta: string): StageResult {
  return { state, meta, failed: false };
}

function stepOf(run: RunOut, key: StepKey) {
  return run.steps.find((step) => step.key === key);
}

function hasList(run: RunOut): boolean {
  return run.draft_list_no !== null || run.final_list_no !== null;
}

function isFeedbackRound(run: RunOut): boolean {
  return run.current_stage_no >= FIRST_FEEDBACK_STAGE_NO;
}

/** The stage a `failed` run shows as failed, or `null` when it hasn't failed. */
function failedStage(run: RunOut): RunStage | null {
  if (run.status !== 'failed') return null;
  if (run.failed_step === 'qna' && !isFeedbackRound(run)) return 'questions';
  return 'specs';
}

function setupStage(run: RunOut): StageResult {
  if (run.status === 'created') return result('current', STAGE_META.setupCurrent);
  return result('done', STAGE_META.done);
}

function questionsStage(run: RunOut): StageResult {
  if (run.status === 'created') return TODO;
  if (failedStage(run) === 'questions') return FAILED;
  if (!isFeedbackRound(run) && run.status === 'qna_waiting') return result('waiting', STAGE_META.waitingForAnswer);
  if (!isFeedbackRound(run) && run.status === 'qna_running') return result('current', STAGE_META.readingAnswer);
  return result('done', stepOf(run, 'qna')?.progress || STAGE_META.done);
}

function specsStage(run: RunOut, questionsState: StageState, specVersion?: number): StageResult {
  if (questionsState !== 'done') return TODO;
  if (failedStage(run) === 'specs') return FAILED;
  if (run.status === 'generating_spec') return result('current', STAGE_META.writingSpecs);
  if (isFeedbackRound(run) && run.status === 'qna_waiting') return result('waiting', STAGE_META.questionAboutChange);
  if (isFeedbackRound(run) && run.status === 'qna_running') return result('current', STAGE_META.updatingSpecs);
  if (run.status === 'spec_ready' && !hasList(run)) return result('current', STAGE_META.readyForReview);
  return result('done', specVersion === undefined ? STAGE_META.done : STAGE_META.specVersion(specVersion));
}

// The meta is the backend's `tasks` step text ("12 cards", "3 of 20 done"); a saved list is done.
function deliveryStage(run: RunOut): StageResult {
  if (run.status === 'generating_tasks') return result('current', STAGE_META.creatingItems);
  if (!hasList(run)) return TODO;
  const progress = stepOf(run, 'tasks')?.progress || STAGE_META.done;
  return result(run.status === 'tasks_draft' ? 'current' : 'done', progress);
}

function lockReason(run: RunOut, stage: RunStage, questionsState: StageState): string | null {
  const locked =
    (stage === 'questions' && run.status === 'created') ||
    (stage === 'specs' && questionsState !== 'done') ||
    (stage === 'delivery' && !hasList(run) && run.status !== 'generating_tasks');
  return locked ? (STAGE_LOCK_REASONS[stage] ?? null) : null;
}

/**
 * The four frontend stages of a run, derived from `RunOut` and never stored.
 * `specVersion` is the highest `latest_version` of the run's documents, shown on a done Specs stage.
 */
export function runStages(run: RunOut, specVersion?: number): RunStageView[] {
  const questions = questionsStage(run);
  const results: Record<RunStage, StageResult> = {
    setup: setupStage(run),
    questions,
    specs: specsStage(run, questions.state, specVersion),
    delivery: deliveryStage(run),
  };
  return RUN_STAGES.map((stage) => ({
    stage,
    ...results[stage],
    lockReason: lockReason(run, stage, questions.state),
  }));
}

/** Where `/runs/:runId` redirects: the first waiting or current stage, else Delivery. */
export function firstOpenStage(stages: RunStageView[]): RunStage {
  const open = stages.find((view) => view.state === 'waiting' || view.state === 'current');
  return open?.stage ?? 'delivery';
}
