import { fireEvent, screen } from '@testing-library/react';
import { API_PATHS } from '@/api/paths';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { RunStatus } from '@/types/api';
import { useStartProject } from './useStartProject';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn().mockReturnValue(null), refresh: vi.fn().mockResolvedValue(null) },
}));
vi.mock('@/features/runs/constants', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/features/runs/constants')>()),
  STATUS_POLL_MS: 10,
}));

const PROJECT_ID = 'project-1';
const RUN_ID = 'run-1';
const MODEL_ERROR = "The AI model couldn't complete the request.";
const FILES_REFUSED = "These files can't be used: scan.pdf (password-protected).";
const INPUT = { name: 'Clinic', text: 'Build it', attachments: [], startDate: '2026-10-12', endDate: '2026-10-30', hoursPerPoint: 8 };

function StartProbe() {
  const { state, start } = useStartProject(PROJECT_ID);
  return (
    <>
      <button onClick={() => void start(INPUT)}>Start</button>
      <output>
        {state.phase} {state.phase === 'done' && state.destination} {state.phase === 'runFailed' && state.error.content}
        {state.phase === 'filesRefused' && state.detail}
      </output>
    </>
  );
}

/** The backend: the message is accepted as `qna_running`, then the status polls go through `statuses`. */
function mockBackend(statuses: RunStatus[]) {
  const left = [...statuses];
  const statusOut = (status: RunStatus) => ({ run_id: RUN_ID, status, stage_no: 1, question: null, documents: [], error: null });
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const { url, method } = input as Request;
    if (url.endsWith(API_PATHS.projectRuns(PROJECT_ID))) return Response.json({ run_id: RUN_ID, run_number: 1 });
    if (url.endsWith(API_PATHS.runStatus(RUN_ID))) {
      return Response.json(statusOut(left.length > 1 ? left.shift()! : left[0]));
    }
    if (method === 'POST') return Response.json(statusOut('qna_running'));
    const error = { seq: 2, stage_no: 1, role: 'system', kind: 'error', content: MODEL_ERROR, error_code: 'model_error' };
    return Response.json({ run_id: RUN_ID, current_stage_no: 1, messages: [error] });
  });
}

describe('useStartProject', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each<[string, RunStatus[], RegExp]>([
    ['the first question', ['qna_running', 'qna_running', 'qna_waiting'], /done questions/],
    ['the specs when there is nothing to ask', ['qna_running', 'generating_spec'], /done specs/],
    ["the run's error when the model fails", ['qna_running', 'failed'], /runFailed .*couldn't complete/],
  ])('keeps running until %s', async (_case, statuses, expected) => {
    mockBackend(statuses);
    renderWithProviders(<StartProbe />);

    fireEvent.click(screen.getByText('Start'));

    expect(await screen.findByText(/running/)).toBeInTheDocument();
    expect(await screen.findByText(expected)).toBeInTheDocument();
  });

  it('shows why the files were refused', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) =>
      (input as Request).url.endsWith(API_PATHS.projectRuns(PROJECT_ID))
        ? Response.json({ run_id: RUN_ID, run_number: 1 })
        : Response.json({ detail: FILES_REFUSED }, { status: 400 }),
    );
    renderWithProviders(<StartProbe />);

    fireEvent.click(screen.getByText('Start'));

    expect(await screen.findByText(new RegExp(`filesRefused .*scan.pdf`))).toBeInTheDocument();
  });
});
