import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ANSWER_NOTES_COPY, CHECK_TURN_COPY, FINAL_CHECK_COPY } from '@/features/runs/constants';
import { SPEC_CHANGES_COPY } from '../constants';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { ChatEntry } from '@/types/api';
import type { ChangeGroup } from '../lib/changeThread';
import { ChangeThread } from './ChangeThread';

const CREATED_AT = '2026-10-01T00:00:00Z';
const FEEDBACK: ChatEntry = {
  seq: 10, stage_no: 2, role: 'user', kind: 'feedback', content: 'What about Redis?', created_at: CREATED_AT,
};
const PERMISSION: ChatEntry = {
  seq: 11, stage_no: 2, role: 'ai', kind: 'question', content: "I'd add Redis for caching. OK?",
  created_at: CREATED_AT, recommendation: 'Redis', kind_detail: 'permission',
};
const ACCEPT = CHECK_TURN_COPY.permission.accept('');

const FINAL_CHECK: ChatEntry = {
  seq: 11, stage_no: 2, role: 'ai', kind: 'question', content: '- Cache: Redis\n\nRegenerate the documents now?',
  created_at: CREATED_AT, recommendation: 'Yes', kind_detail: 'question', is_final_check: true,
};

function renderThread(
  entries: ChatEntry[],
  awaitingAnswer: boolean,
  onAccept = vi.fn(),
  busyLabel: string | null = null,
  onDecline = vi.fn(),
) {
  const groups: ChangeGroup[] = [{ stageNo: 2, label: 'Change 1', entries }];
  renderWithProviders(
    <ChangeThread
      groups={groups}
      pending={null}
      busyLabel={busyLabel}
      awaitingAnswer={awaitingAnswer}
      onRetry={vi.fn()}
      onAccept={onAccept}
      onDecline={onDecline}
    />,
  );
  return onAccept;
}

describe('ChangeThread', () => {
  it('shows a reply entry', () => {
    const reply: ChatEntry = {
      seq: 11, stage_no: 2, role: 'ai', kind: 'reply', content: 'No, the database is Postgres.', created_at: CREATED_AT,
    };
    renderThread([FEEDBACK, reply], false);
    expect(screen.getByText(reply.content)).toBeInTheDocument();
  });

  it("shows a change's files and whose pictures weren't read", () => {
    renderThread([{ ...FEEDBACK, attachments: [{ name: 'brd.docx' }, { name: 'scan.pdf' }], unread_images: ['brd.docx'] }], false);
    expect(screen.getByText('brd.docx, scan.pdf')).toBeInTheDocument();
    expect(screen.getByText(/Some pictures in brd\.docx weren't read/)).toBeInTheDocument();
  });

  it('accepts the open check turn', async () => {
    const user = userEvent.setup();
    const onAccept = renderThread([FEEDBACK, PERMISSION], true);

    await user.click(screen.getByRole('button', { name: ACCEPT }));

    expect(onAccept).toHaveBeenCalledOnce();
  });

  it('has no accept button once the check is answered, and tags the answer', () => {
    const answer: ChatEntry = {
      seq: 12, stage_no: 2, role: 'user', kind: 'answer', content: 'Yes', created_at: CREATED_AT, status: 'saved',
      saved: [{ topic: 'cache', value: 'Redis', status: 'assumption_confirmed' }],
    };
    renderThread([FEEDBACK, PERMISSION, answer], true);

    expect(screen.queryByRole('button', { name: ACCEPT })).not.toBeInTheDocument();
    expect(screen.getByText(ANSWER_NOTES_COPY.assumptionConfirmed('Redis'))).toBeInTheDocument();
  });

  it('has no accept button while the run is not waiting for an answer', () => {
    renderThread([FEEDBACK, PERMISSION], false);
    expect(screen.queryByRole('button', { name: ACCEPT })).not.toBeInTheDocument();
  });

  it('regenerates or declines the open final check in one click', async () => {
    const user = userEvent.setup();
    const onAccept = vi.fn();
    const onDecline = vi.fn();
    renderThread([FEEDBACK, FINAL_CHECK], true, onAccept, null, onDecline);

    await user.click(screen.getByRole('button', { name: FINAL_CHECK_COPY.regenerate }));
    await user.click(screen.getByRole('button', { name: FINAL_CHECK_COPY.decline }));

    expect(onAccept).toHaveBeenCalledOnce();
    expect(onDecline).toHaveBeenCalledOnce();
  });

  it('has no final check buttons once the check is answered', () => {
    const answer: ChatEntry = {
      seq: 12, stage_no: 2, role: 'user', kind: 'answer', content: 'No', created_at: CREATED_AT, status: 'not_saved',
    };
    renderThread([FEEDBACK, FINAL_CHECK, answer], true);
    expect(screen.queryByRole('button', { name: FINAL_CHECK_COPY.regenerate })).not.toBeInTheDocument();
  });

  it('has no final check buttons while the run is not waiting for an answer', () => {
    renderThread([FEEDBACK, FINAL_CHECK], false);
    expect(screen.queryByRole('button', { name: FINAL_CHECK_COPY.decline })).not.toBeInTheDocument();
  });

  it('shows the busy label as a status', () => {
    renderThread([FEEDBACK], false, vi.fn(), SPEC_CHANGES_COPY.thinking);
    expect(screen.getByRole('status')).toHaveTextContent(SPEC_CHANGES_COPY.thinking);
  });
});
