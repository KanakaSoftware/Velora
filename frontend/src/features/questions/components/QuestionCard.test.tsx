import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ACCEPT_REPLY, CHECK_TURN_COPY, FINAL_CHECK_COPY } from '@/features/runs/constants';
import { NOT_BLOCKED } from '@/features/settings/lib/runRequirements';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { ChatEntry } from '@/types/api';
import { QUESTIONS_COPY } from '../constants';
import { QuestionCard } from './QuestionCard';

function question(extra: Partial<ChatEntry>): ChatEntry {
  return {
    seq: 3, stage_no: 1, role: 'ai', kind: 'question', content: 'Which database?',
    created_at: '2026-10-01T00:00:00Z', recommendation: 'Postgres', ...extra,
  };
}

function renderCard(entry: ChatEntry, onSubmit = vi.fn()) {
  renderWithProviders(
    <QuestionCard runId="run-1" question={entry} error={null} runBlock={NOT_BLOCKED} onSubmit={onSubmit} />,
  );
  return onSubmit;
}

describe('QuestionCard', () => {
  it('offers the suggestion on a normal question', () => {
    renderCard(question({ kind_detail: 'question' }));
    expect(screen.getByRole('button', { name: new RegExp(QUESTIONS_COPY.suggested) })).toBeInTheDocument();
  });

  it('accepts a permission check with "Yes" and hides the suggestion', async () => {
    const user = userEvent.setup();
    const onSubmit = renderCard(question({ kind_detail: 'permission', content: "I'd go with Postgres. OK?" }));

    expect(screen.queryByRole('button', { name: new RegExp(QUESTIONS_COPY.suggested) })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: CHECK_TURN_COPY.permission.accept('') }));

    expect(onSubmit).toHaveBeenCalledWith(ACCEPT_REPLY);
  });

  it('moves to the answer box to pick another value', async () => {
    const user = userEvent.setup();
    renderCard(question({ kind_detail: 'confirm_value', recommendation: 'omkar' }));

    screen.getByRole('textbox').blur();
    await user.click(screen.getByRole('button', { name: CHECK_TURN_COPY.confirm_value.change }));

    expect(screen.getByRole('textbox')).toHaveFocus();
  });

  describe('final check', () => {
    const finalCheck = question({
      kind_detail: 'question',
      is_final_check: true,
      recommendation: 'Yes',
      content: 'I have a clear picture.\n- Stack: React\n- Scope: all documents\n\nGenerate the documents now?',
    });

    it('generates with "Yes" in one click and hides the suggestion', async () => {
      const user = userEvent.setup();
      const onSubmit = renderCard(finalCheck);

      expect(screen.queryByRole('button', { name: new RegExp(QUESTIONS_COPY.suggested) })).not.toBeInTheDocument();
      await user.click(screen.getByRole('button', { name: FINAL_CHECK_COPY.generate }));

      expect(onSubmit).toHaveBeenCalledWith(ACCEPT_REPLY);
    });

    it('moves to the answer box to change something', async () => {
      const user = userEvent.setup();
      renderCard(finalCheck);

      screen.getByRole('textbox').blur();
      await user.click(screen.getByRole('button', { name: FINAL_CHECK_COPY.change }));

      expect(screen.getByRole('textbox')).toHaveFocus();
    });

    it('keeps the line breaks of the summary', () => {
      renderCard(finalCheck);
      const lead = screen.getByText(/I have a clear picture/);

      expect(lead.textContent).toBe('I have a clear picture.\n- Stack: React\n- Scope: all documents');
      expect(lead).toHaveClass('whitespace-pre-line');
    });
  });
});
