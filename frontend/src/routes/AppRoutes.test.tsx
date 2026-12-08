import { screen } from '@testing-library/react';
import { CurrentPath, renderWithProviders } from '@/test/renderWithProviders';
import AppRoutes from './AppRoutes';

vi.mock('@/services/authService', () => ({
  authService: { getConfig: vi.fn(() => new Promise(() => {})) },
}));

describe('AppRoutes', () => {
  it.each(['/sign-up', '/forgot-password', '/reset-password?mode=resetPassword&oobCode=x'])(
    'sends the removed %s to sign-in',
    async (path) => {
      renderWithProviders(
        <>
          <AppRoutes />
          <CurrentPath />
        </>,
        { initialEntries: [path] },
      );

      expect(await screen.findByTestId('current-path')).toHaveTextContent(/^\/sign-in$/);
    },
  );
});
