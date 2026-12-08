import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { HOURS_PER_POINT_COPY } from '../constants';
import { HoursPerPointField } from './HoursPerPointField';

function Harness() {
  const [value, setValue] = useState('8');
  return <HoursPerPointField value={value} onChange={setValue} />;
}

describe('HoursPerPointField', () => {
  it('shows no error while typing, then one after leaving the field, which follows later changes', async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const field = screen.getByLabelText(HOURS_PER_POINT_COPY.name);

    await user.clear(field);
    expect(screen.queryByText(HOURS_PER_POINT_COPY.error)).not.toBeInTheDocument();
    await user.tab();
    expect(screen.getByText(HOURS_PER_POINT_COPY.error)).toBeInTheDocument();
    await user.type(field, '4');
    expect(screen.queryByText(HOURS_PER_POINT_COPY.error)).not.toBeInTheDocument();
  });
});
