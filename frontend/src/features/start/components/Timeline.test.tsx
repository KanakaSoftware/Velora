import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { HOURS_PER_POINT_COPY, START_COPY } from '../constants';
import { Timeline, type TimelineRange } from './Timeline';

const RANGE: TimelineRange = { start: '2026-10-22', end: '2026-11-30', hoursPerPoint: '8' };

function Harness() {
  const [range, setRange] = useState(RANGE);
  return <Timeline range={range} onChange={setRange} />;
}

describe('Timeline', () => {
  it('shows the point value after the dates when read-only', () => {
    render(<Timeline range={{ ...RANGE, hoursPerPoint: '4' }} readOnly />);

    expect(screen.getByText(/4 hours per story point/)).toBeInTheDocument();
    expect(screen.queryByLabelText(HOURS_PER_POINT_COPY.name)).not.toBeInTheDocument();
  });

  it('keeps the dates and the point value open for editing, even once an end date is set', async () => {
    const user = userEvent.setup();
    render(<Harness />);

    expect(screen.getByRole('button', { name: new RegExp(START_COPY.timeline.end) })).toBeInTheDocument();
    const field = screen.getByLabelText(HOURS_PER_POINT_COPY.name);
    await user.clear(field);
    await user.type(field, '6');

    expect(field).toHaveValue('6');
    expect(screen.queryByText(/hours per story point/)).not.toBeInTheDocument();
  });
});
