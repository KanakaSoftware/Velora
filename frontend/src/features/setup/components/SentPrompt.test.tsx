import { render, screen } from '@testing-library/react';
import { SETUP_COPY } from '../constants';
import { SentPrompt } from './SentPrompt';

describe('SentPrompt', () => {
  it('shows the whole prompt with its line breaks', () => {
    const prompt = 'Build a clinic app for patients, appointments and billing.\n\nDoctors see their day.';
    render(<SentPrompt prompt={prompt} />);
    expect(screen.getByRole('region', { name: SETUP_COPY.promptLabel }).textContent).toBe(prompt);
  });

  it('says no description was given when the prompt is empty', () => {
    render(<SentPrompt prompt="" />);
    expect(screen.getByRole('region', { name: SETUP_COPY.promptLabel })).toHaveTextContent(SETUP_COPY.promptEmpty);
  });
});
