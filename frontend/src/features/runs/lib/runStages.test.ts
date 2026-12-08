import type { RunOut, RunStage, RunStep } from '@/types/api';
import { firstOpenStage, runStages, type RunStageView } from './runStages';

const BRAIN_PROGRESS = '6 answered';

function step(key: RunStep['key'], extra: Partial<RunStep> = {}): RunStep {
  return { key, name: key, state: 'not_started', progress: '', ...extra };
}

function makeRun(overrides: Partial<RunOut> = {}, tasksStep: Partial<RunStep> = {}): RunOut {
  return {
    run_id: 'run-1',
    project_id: 'project-1',
    run_number: 1,
    note: null,
    start_date: '2026-10-01',
    target_end_date: '2026-10-31',
    hours_per_point: 8,
    status: 'created',
    current_stage_no: 0,
    failed_step: null,
    error: null,
    steps: [
      step('setup'),
      step('qna', { progress: BRAIN_PROGRESS }),
      step('specs'),
      step('tasks', tasksStep),
    ],
    created_at: '2026-10-01T08:00:00Z',
    updated_at: '2026-10-01T08:00:00Z',
    task_source_versions: null,
    final_source_versions: null,
    draft_list_no: null,
    final_list_no: null,
    schedule_overflow: false,
    tasks_finalized_at: null,
    specs_changed_since_tasks: false,
    ...overrides,
  };
}

function stageOf(stages: RunStageView[], stage: RunStage): RunStageView {
  const view = stages.find((s) => s.stage === stage);
  if (!view) throw new Error(`No ${stage} stage`);
  return view;
}

function summary(stages: RunStageView[]) {
  return stages.map(({ stage, state, meta }) => `${stage}:${state}:${meta}`);
}

describe('runStages', () => {
  it('returns the four stages in order', () => {
    expect(runStages(makeRun()).map((s) => s.stage)).toEqual(['setup', 'questions', 'specs', 'delivery']);
  });

  describe('created', () => {
    const stages = runStages(makeRun());

    it('makes Setup current and every later stage todo', () => {
      expect(summary(stages)).toEqual([
        'setup:current:Add what we should read',
        'questions:todo:',
        'specs:todo:',
        'delivery:todo:',
      ]);
    });

    it('locks Pick my Brain, Specs and Delivery', () => {
      expect(stages.map((s) => s.lockReason)).toEqual([
        null,
        'Add what we should read and continue first',
        'Answer the remaining questions first',
        'Review the specs and continue first',
      ]);
    });
  });

  describe('stage 1 questions', () => {
    it('waits for an answer in qna_waiting', () => {
      const stages = runStages(makeRun({ status: 'qna_waiting', current_stage_no: 1 }));
      expect(summary(stages)).toEqual([
        'setup:done:Done',
        'questions:waiting:Waiting for your answer',
        'specs:todo:',
        'delivery:todo:',
      ]);
      expect(stageOf(stages, 'questions').lockReason).toBeNull();
      expect(stageOf(stages, 'specs').lockReason).toBe('Answer the remaining questions first');
    });

    it('reads the answer in qna_running', () => {
      const stages = runStages(makeRun({ status: 'qna_running', current_stage_no: 1 }));
      expect(stageOf(stages, 'questions')).toMatchObject({ state: 'current', meta: 'Reading your answer…' });
    });
  });

  describe('specs', () => {
    it('writes the specs in generating_spec, with Pick my Brain done', () => {
      const stages = runStages(makeRun({ status: 'generating_spec', current_stage_no: 1 }));
      expect(stageOf(stages, 'questions')).toMatchObject({ state: 'done', meta: BRAIN_PROGRESS });
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'current', meta: 'Writing the specs…', lockReason: null });
      expect(stageOf(stages, 'delivery').lockReason).toBe('Review the specs and continue first');
    });

    it('is ready for review in spec_ready with no list', () => {
      const stages = runStages(makeRun({ status: 'spec_ready', current_stage_no: 1 }));
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'current', meta: 'Ready for your review' });
      expect(stageOf(stages, 'delivery')).toMatchObject({ state: 'todo' });
    });

    it('asks a question about a change at stage 2 or later', () => {
      const stages = runStages(makeRun({ status: 'qna_waiting', current_stage_no: 2 }));
      expect(stageOf(stages, 'questions')).toMatchObject({ state: 'done', meta: BRAIN_PROGRESS });
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'waiting', meta: 'A question about your change' });
    });

    it('updates the specs while a change is read', () => {
      const stages = runStages(makeRun({ status: 'qna_running', current_stage_no: 3 }));
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'current', meta: 'Updating the specs…' });
    });

    it('shows the spec version once done', () => {
      const run = makeRun({ status: 'generating_tasks', current_stage_no: 1 });
      expect(stageOf(runStages(run, 3), 'specs')).toMatchObject({ state: 'done', meta: 'v3' });
    });

    it('shows Done without a spec version', () => {
      const run = makeRun({ status: 'generating_tasks', current_stage_no: 1 });
      expect(stageOf(runStages(run), 'specs')).toMatchObject({ state: 'done', meta: 'Done' });
    });
  });

  describe('delivery', () => {
    it('creates items in generating_tasks, unlocked before any list exists', () => {
      const stages = runStages(makeRun({ status: 'generating_tasks', current_stage_no: 1 }));
      expect(stageOf(stages, 'delivery')).toMatchObject({
        state: 'current',
        meta: 'Creating items…',
        lockReason: null,
      });
    });

    it('shows the draft as current, with the backend text', () => {
      const run = makeRun({ status: 'tasks_draft', current_stage_no: 1, draft_list_no: 1 }, { progress: '24 cards' });
      expect(stageOf(runStages(run), 'delivery')).toMatchObject({ state: 'current', meta: '24 cards' });
    });

    it('is done once the list is saved, with the backend text', () => {
      const run = makeRun(
        { status: 'tasks_finalized', current_stage_no: 1, final_list_no: 1 },
        { progress: '1 of 3 done' },
      );
      const stages = runStages(run, 1);
      expect(summary(stages)).toEqual([
        'setup:done:Done',
        `questions:done:${BRAIN_PROGRESS}`,
        'specs:done:v1',
        'delivery:done:1 of 3 done',
      ]);
      expect(stages.every((s) => s.lockReason === null)).toBe(true);
    });
  });

  describe('a feedback round after a saved list', () => {
    const run = makeRun(
      { status: 'generating_spec', current_stage_no: 2, final_list_no: 1 },
      { progress: '2 of 8 done' },
    );
    const stages = runStages(run, 1);

    it('makes Specs current and keeps Delivery done', () => {
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'current', meta: 'Writing the specs…' });
      expect(stageOf(stages, 'delivery')).toMatchObject({ state: 'done', meta: '2 of 8 done' });
    });

    it('opens Specs first', () => {
      expect(firstOpenStage(stages)).toBe('specs');
    });
  });

  describe('failed', () => {
    it('marks Pick my Brain when questions failed in stage 1', () => {
      const stages = runStages(makeRun({ status: 'failed', current_stage_no: 1, failed_step: 'qna' }));
      expect(stageOf(stages, 'questions')).toMatchObject({ state: 'current', meta: 'Failed', failed: true });
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'todo', failed: false });
    });

    it('marks Specs when questions failed during a change', () => {
      const stages = runStages(makeRun({ status: 'failed', current_stage_no: 2, failed_step: 'qna' }));
      expect(stageOf(stages, 'questions')).toMatchObject({ state: 'done', failed: false });
      expect(stageOf(stages, 'specs')).toMatchObject({ state: 'current', meta: 'Failed', failed: true });
    });

    it('marks Specs when the specs failed', () => {
      const stages = runStages(makeRun({ status: 'failed', current_stage_no: 1, failed_step: 'spec' }));
      expect(summary(stages)).toEqual([
        'setup:done:Done',
        `questions:done:${BRAIN_PROGRESS}`,
        'specs:current:Failed',
        'delivery:todo:',
      ]);
    });
  });
});

describe('firstOpenStage', () => {
  it('opens Setup for a new run', () => {
    expect(firstOpenStage(runStages(makeRun()))).toBe('setup');
  });

  it('opens the first waiting stage', () => {
    expect(firstOpenStage(runStages(makeRun({ status: 'qna_waiting', current_stage_no: 1 })))).toBe('questions');
  });

  it('opens Delivery when every stage is done', () => {
    const run = makeRun(
      { status: 'tasks_finalized', current_stage_no: 1, final_list_no: 1 },
      { progress: '4 of 4 done' },
    );
    expect(firstOpenStage(runStages(run))).toBe('delivery');
  });
});
