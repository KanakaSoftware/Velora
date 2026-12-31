import { fireEvent, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { API_PATHS } from '@/api/paths';
import { COMPOSER_COPY } from '@/constants/composer';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { RunStatus } from '@/types/api';
import { SPEC_CHANGES_COPY } from '../constants';
import { SpecChangesPanel } from './SpecChangesPanel';

vi.mock('@/services/authService', () => ({
  authService: { getAccessToken: vi.fn().mockReturnValue(null), refresh: vi.fn().mockResolvedValue(null) },
}));
vi.mock('@/features/settings/hooks/useRunRequirement', () => ({
  useRunRequirement: () => ({ blocked: false, reason: null }),
}));

const RUN_ID = 'run-1';
const CHANGE = 'Follow the attached document';
const REFUSAL = "These files can't be used: brd.pdf (password-protected).";
const ACCEPTED = () => Response.json({ run_id: RUN_ID, status: 'qna_running', stage_no: 2, question: null });
const REFUSED = () => Response.json({ detail: REFUSAL }, { status: 400 });

/** Answers each send with the next of `replies`; returns the forms sent. */
function mockBackend(...replies: (() => Response)[]): FormData[] {
  const sent: FormData[] = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === 'POST' && request.url.endsWith(API_PATHS.runMessages(RUN_ID))) {
      sent.push(await request.formData());
      return replies[sent.length - 1]();
    }
    return Response.json({ run_id: RUN_ID, current_stage_no: 1, messages: [] });
  });
  return sent;
}

const renderPanel = (status: RunStatus = 'spec_ready') =>
  renderWithProviders(<SpecChangesPanel runId={RUN_ID} status={status} onClose={vi.fn()} />);
const fileInput = () => document.querySelector<HTMLInputElement>('input[type="file"]')!;
const sendButton = () => screen.getByRole('button', { name: SPEC_CHANGES_COPY.send });

async function sendChangeWithFile() {
  const user = userEvent.setup({ applyAccept: false });
  await user.upload(fileInput(), new File(['x'], 'brd.pdf'));
  await screen.findByRole('button', { name: 'Remove brd.pdf' });
  await user.type(screen.getByRole('textbox'), CHANGE);
  await waitFor(() => expect(sendButton()).toBeEnabled());
  await user.click(sendButton());
}

describe('SpecChangesPanel', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('sends a change with its files and lists them under the message', async () => {
    const sent = mockBackend(ACCEPTED);
    renderPanel();
    await sendChangeWithFile();

    expect(await screen.findByText('brd.pdf')).toBeInTheDocument();
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].get('feedback')).toBe(CHANGE);
    expect((sent[0].getAll('files') as File[]).map(({ name }) => name)).toEqual(['brd.pdf']);
    expect(screen.queryByRole('button', { name: 'Remove brd.pdf' })).not.toBeInTheDocument();
    expect(screen.getByRole('textbox')).toHaveValue('');
  });

  it('sends a file without text, and nothing without either', async () => {
    const sent = mockBackend(ACCEPTED);
    renderPanel();
    const user = userEvent.setup({ applyAccept: false });
    expect(sendButton()).toBeDisabled();

    await user.upload(fileInput(), new File(['x'], 'brd.pdf'));
    await waitFor(() => expect(sendButton()).toBeEnabled());
    await user.click(sendButton());

    expect(await screen.findByText('brd.pdf')).toBeInTheDocument();
    await waitFor(() => expect(sent).toHaveLength(1));
    expect((sent[0].getAll('files') as File[]).map(({ name }) => name)).toEqual(['brd.pdf']);
  });

  it('keeps the text and files with the reason when the files are refused', async () => {
    mockBackend(REFUSED);
    renderPanel();
    await sendChangeWithFile();

    expect(await screen.findByRole('alert')).toHaveTextContent(REFUSAL);
    expect(screen.getByRole('textbox')).toHaveValue(CHANGE);
    expect(screen.getByRole('button', { name: 'Remove brd.pdf' })).toBeInTheDocument();
    expect(screen.queryByText(SPEC_CHANGES_COPY.notSent)).not.toBeInTheDocument();
  });

  it('sends the files again on retry', async () => {
    const sent = mockBackend(() => Response.json({}, { status: 500 }), ACCEPTED);
    renderPanel();
    await sendChangeWithFile();

    fireEvent.click(await screen.findByRole('button', { name: SPEC_CHANGES_COPY.retry }));

    await waitFor(() => expect(sent).toHaveLength(2));
    expect((sent[1].getAll('files') as File[]).map(({ name }) => name)).toEqual(['brd.pdf']);
  });

  it('names a file of another type', async () => {
    mockBackend();
    renderPanel();
    const user = userEvent.setup({ applyAccept: false });
    await user.upload(fileInput(), new File(['x'], 'plan.doc'));
    expect(await screen.findByRole('alert')).toHaveTextContent(COMPOSER_COPY.unsupportedFiles('plan.doc'));
  });

  it('offers no files while a question is open', () => {
    mockBackend();
    renderPanel('qna_waiting');
    expect(screen.queryByRole('button', { name: SPEC_CHANGES_COPY.attach })).not.toBeInTheDocument();
  });

  it('keeps a file attached before a question out of the answer, for the next change', async () => {
    const sent = mockBackend(ACCEPTED);
    const { rerender } = renderPanel();
    const user = userEvent.setup({ applyAccept: false });
    await user.upload(fileInput(), new File(['x'], 'brd.pdf'));
    await screen.findByRole('button', { name: 'Remove brd.pdf' });

    rerender(<SpecChangesPanel runId={RUN_ID} status="qna_waiting" onClose={vi.fn()} />);
    expect(screen.queryByRole('button', { name: 'Remove brd.pdf' })).not.toBeInTheDocument();
    await user.type(screen.getByRole('textbox'), 'Postgres');
    await user.click(sendButton());

    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].get('answer')).toBe('Postgres');
    expect(sent[0].getAll('files')).toEqual([]);

    rerender(<SpecChangesPanel runId={RUN_ID} status="spec_ready" onClose={vi.fn()} />);
    expect(await screen.findByRole('button', { name: 'Remove brd.pdf' })).toBeInTheDocument();
  });

  it.each<[RunStatus, boolean]>([
    ['spec_ready', true],
    ['qna_waiting', false],
  ])('while %s, attaches a pasted screenshot: %s', async (status, attached) => {
    mockBackend();
    renderPanel(status);
    const screenshot = new File(['x'], 'image.png', { type: 'image/png' });
    const items = [{ kind: 'file', type: screenshot.type, getAsFile: () => screenshot }];

    const notHandled = fireEvent.paste(screen.getByRole('textbox'), {
      clipboardData: { types: ['Files'], items, files: [screenshot] },
    });

    expect(notHandled).toBe(!attached);
    if (attached) expect(await screen.findByRole('button', { name: 'Remove image.png' })).toBeInTheDocument();
  });
});
