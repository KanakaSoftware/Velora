import type { RunOut } from '@/types/api';
import { deliveryView } from './deliveryView';

function run(overrides: Partial<RunOut>): RunOut {
  return {
    run_id: 'r',
    project_id: 'p',
    run_number: 1,
    note: null,
    start_date: '2026-10-01',
    target_end_date: '2026-10-15',
    hours_per_point: 8,
    status: 'tasks_finalized',
    current_stage_no: 1,
    failed_step: null,
    error: null,
    steps: [],
    created_at: '2026-10-01T09:00:00Z',
    updated_at: '2026-10-01T09:00:00Z',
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

describe('deliveryView', () => {
  it('opens Plan review while a draft exists', () => {
    expect(deliveryView(run({ status: 'tasks_draft', draft_list_no: 2, final_list_no: 1 }))).toBe('plan');
  });

  it('opens Plan review while items are being generated', () => {
    expect(deliveryView(run({ status: 'generating_tasks', final_list_no: 1 }))).toBe('plan');
  });

  it('opens Plan review when there is no final list', () => {
    expect(deliveryView(run({ status: 'spec_ready' }))).toBe('plan');
  });

  it('opens the Board when a final list exists and there is no draft', () => {
    expect(deliveryView(run({ final_list_no: 1 }))).toBe('board');
  });
});
