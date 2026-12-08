import { screen } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';

const NEXT_MONTH = /next month/i;
const PICKED_DAY = /15th/;

/** Opens the `DatePicker` labelled `label` and picks the 15th of next month (always after today). */
export async function pickDate(user: UserEvent, label: string): Promise<void> {
  await user.click(screen.getByRole('button', { name: new RegExp(`^${label}:`) }));
  await user.click(await screen.findByRole('button', { name: NEXT_MONTH }));
  await user.click(screen.getByRole('button', { name: PICKED_DAY }));
}
