import { render, screen } from '@testing-library/react';
import { ResultMessage, ResultWarnings } from './ConnectionResult';

describe('ResultMessage', () => {
  it('shows a pass as status text and a failure as an alert', () => {
    const { rerender } = render(<ResultMessage result={{ ok: true, message: 'Connection works.', warnings: [] }} />);
    expect(screen.getByRole('status')).toHaveTextContent('Connection works.');

    rerender(<ResultMessage result={{ ok: false, message: 'password authentication failed' }} />);
    expect(screen.getByRole('alert')).toHaveTextContent('password authentication failed');
  });
});

describe('ResultWarnings', () => {
  it('shows each Ollama warning after a pass, and none after a failure', () => {
    const { rerender } = render(
      <ResultWarnings result={{ ok: true, message: 'Saved.', warnings: ['Small model', 'Small context'] }} />,
    );
    expect(screen.getByText('Small model')).toBeInTheDocument();
    expect(screen.getByText('Small context')).toBeInTheDocument();

    rerender(<ResultWarnings result={{ ok: false, message: 'Timeout' }} />);
    expect(screen.queryByText('Small model')).not.toBeInTheDocument();
  });
});
