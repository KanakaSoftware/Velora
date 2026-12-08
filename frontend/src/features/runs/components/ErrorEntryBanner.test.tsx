import { screen } from '@testing-library/react';
import { SETTINGS_COPY } from '@/features/settings/constants';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { ChatEntry } from '@/types/api';
import { ErrorEntryBanner } from './ErrorEntryBanner';

const MODEL_ERROR_TEXT = "The AI model couldn't complete the request. Check the model in Settings.";

function errorEntry(fields: Partial<ChatEntry>): ChatEntry {
  return { seq: 4, stage_no: 1, role: 'system', kind: 'error', content: MODEL_ERROR_TEXT, created_at: '', ...fields };
}

describe('ErrorEntryBanner', () => {
  it("shows the entry's text with Open Settings for a model error", () => {
    renderWithProviders(<ErrorEntryBanner entry={errorEntry({ error_code: 'model_error' })} />);

    expect(screen.getByText(MODEL_ERROR_TEXT)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: SETTINGS_COPY.openSettings })).toHaveAttribute('href', '/app/settings');
  });

  it('has no link for other failures', () => {
    renderWithProviders(<ErrorEntryBanner entry={errorEntry({ error_code: 'spec_failed', content: 'Spec generation failed.' })} />);

    expect(screen.getByText('Spec generation failed.')).toBeInTheDocument();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });
});
