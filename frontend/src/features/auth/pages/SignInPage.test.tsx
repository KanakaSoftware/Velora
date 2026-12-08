import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes, useLocation } from 'react-router-dom';
import { AuthError } from '@/services/authError';
import { authService } from '@/services/authService';
import { setAuthInitialized } from '@/store/authSlice';
import { makeStore } from '@/store/store';
import { renderWithProviders } from '@/test/renderWithProviders';
import type { AuthConfigOut } from '@/types/api';
import { LOADING_LABEL } from '@/constants/app';
import { AUTH_COPY, SIGN_IN_FALLBACK_ERROR } from '../constants';
import { AUTH_MESSAGES, EMAIL_MAX_LENGTH } from '../schemas';
import SignInPage from './SignInPage';

vi.mock('@/services/authService', () => ({
  authService: { getConfig: vi.fn(), signIn: vi.fn(), startOAuth: vi.fn() },
}));

const getConfig = vi.mocked(authService.getConfig);
const signIn = vi.mocked(authService.signIn);
const startOAuth = vi.mocked(authService.startOAuth);

const SINGLE: AuthConfigOut = { provider: 'single', provider_name: null };
const GOOGLE: AuthConfigOut = { provider: 'oauth', provider_name: 'Google' };
const HOME_TEXT = 'App home';

function CurrentSearch() {
  return <output data-testid="current-search">{useLocation().search}</output>;
}

function renderSignIn({ path = '/sign-in', sessionChecked = true } = {}) {
  const store = makeStore();
  if (sessionChecked) store.dispatch(setAuthInitialized());
  return renderWithProviders(
    <>
      <Routes>
        <Route path="/sign-in" element={<SignInPage />} />
        <Route path="/app" element={<p>{HOME_TEXT}</p>} />
      </Routes>
      <CurrentSearch />
    </>,
    { store, initialEntries: [path] },
  );
}

async function submit(email: string, password: string) {
  const user = userEvent.setup();
  const submitButton = await screen.findByRole('button', { name: 'Sign in' });
  // Paste, not type: typing a 264-char address key by key can exceed the test timeout.
  if (email) {
    await user.click(screen.getByLabelText('Work email'));
    await user.paste(email);
  }
  if (password) await user.type(screen.getByLabelText('Password'), password);
  await user.click(submitButton);
}

describe('SignInPage', () => {
  beforeEach(() => {
    getConfig.mockReset().mockResolvedValue(SINGLE);
    signIn.mockReset();
    startOAuth.mockReset();
  });

  describe('loading', () => {
    it('shows the spinner while the config loads', () => {
      getConfig.mockReturnValue(new Promise(() => {}));
      renderSignIn();

      expect(screen.getByText(LOADING_LABEL)).toBeInTheDocument();
      expect(screen.queryByLabelText('Work email')).not.toBeInTheDocument();
    });

    it('shows the spinner until the startup session check is done', async () => {
      renderSignIn({ sessionChecked: false });

      await waitFor(() => expect(getConfig).toHaveBeenCalled());
      expect(screen.getByText(LOADING_LABEL)).toBeInTheDocument();
      expect(screen.queryByLabelText('Work email')).not.toBeInTheDocument();
    });

    it("shows the banner and Try again when the config can't load, and retries", async () => {
      const user = userEvent.setup();
      getConfig.mockRejectedValueOnce(new TypeError('Failed to fetch'));
      renderSignIn();

      expect(await screen.findByRole('alert')).toHaveTextContent(AUTH_COPY.signIn.configLoadFailed);
      await user.click(screen.getByRole('button', { name: AUTH_COPY.signIn.tryAgain }));

      expect(await screen.findByLabelText('Work email')).toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      expect(getConfig).toHaveBeenCalledTimes(2);
    });
  });

  describe('single provider', () => {
    it('shows both field messages when the form is empty', async () => {
      renderSignIn();
      await submit('', '');

      expect(await screen.findByText(AUTH_MESSAGES.emailRequired)).toBeInTheDocument();
      expect(screen.getByText(AUTH_MESSAGES.passwordRequired)).toBeInTheDocument();
      expect(signIn).not.toHaveBeenCalled();
    });

    it('shows the invalid email message for a malformed email', async () => {
      renderSignIn();
      await submit('not-an-email', 'secret');

      expect(await screen.findByText(AUTH_MESSAGES.emailInvalid)).toBeInTheDocument();
      expect(signIn).not.toHaveBeenCalled();
    });

    it('rejects an email over the length limit', async () => {
      renderSignIn();
      await submit(`${'a'.repeat(EMAIL_MAX_LENGTH)}@gmail.com`, 'secret');

      expect(await screen.findByText(AUTH_MESSAGES.emailTooLong)).toBeInTheDocument();
      expect(signIn).not.toHaveBeenCalled();
    });

    it.each([
      ['a 401', new AuthError(401, 'ignored'), "That email and password don't match."],
      ['a 429', new AuthError(429, 'ignored'), 'Too many failed attempts. Try again in a few minutes.'],
      ['another status', new AuthError(500, null), SIGN_IN_FALLBACK_ERROR],
      ['a network error', new TypeError('Failed to fetch'), SIGN_IN_FALLBACK_ERROR],
    ])('maps %s to its banner text', async (_case, error, bannerText) => {
      signIn.mockRejectedValue(error);
      renderSignIn();
      await submit('dana@example.com', 'secret');

      expect(await screen.findByRole('alert')).toHaveTextContent(bannerText);
    });

    it('signs in and goes to /app', async () => {
      signIn.mockResolvedValue({ email: 'dana@example.com' });
      renderSignIn();
      await submit('dana@example.com', 'secret');

      expect(await screen.findByText(HOME_TEXT)).toBeInTheDocument();
      expect(signIn).toHaveBeenCalledWith('dana@example.com', 'secret');
    });

    it('has no sign-up or forgot-password links', async () => {
      renderSignIn();

      await screen.findByLabelText('Work email');
      expect(screen.queryByRole('link')).not.toBeInTheDocument();
      expect(screen.queryByText(/sign up/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/forgot/i)).not.toBeInTheDocument();
    });

    it('toggles password visibility', async () => {
      const user = userEvent.setup();
      renderSignIn();

      const input = await screen.findByLabelText('Password');
      expect(input).toHaveAttribute('type', 'password');
      await user.click(screen.getByRole('button', { name: 'Show password' }));
      await waitFor(() => expect(input).toHaveAttribute('type', 'text'));
    });
  });

  describe('oauth provider', () => {
    it.each([
      ['Google', GOOGLE, 'Continue with Google'],
      ['no name', { provider: 'oauth', provider_name: null } satisfies AuthConfigOut, 'Continue with single sign-on'],
    ])('labels the button for %s', async (_case, config, label) => {
      getConfig.mockResolvedValue(config);
      renderSignIn();

      expect(await screen.findByRole('button', { name: label })).toBeInTheDocument();
      expect(screen.queryByLabelText('Work email')).not.toBeInTheDocument();
    });

    it('renders the provider name as text, never as HTML', async () => {
      getConfig.mockResolvedValue({ provider: 'oauth', provider_name: '<b>Acme</b>' });
      renderSignIn();

      expect(await screen.findByRole('button', { name: 'Continue with <b>Acme</b>' })).toBeInTheDocument();
    });

    it('starts the provider sign-in and reads Redirecting…', async () => {
      const user = userEvent.setup();
      getConfig.mockResolvedValue(GOOGLE);
      renderSignIn();

      await user.click(await screen.findByRole('button', { name: 'Continue with Google' }));

      expect(startOAuth).toHaveBeenCalledOnce();
      expect(screen.getByRole('button', { name: AUTH_COPY.signIn.redirecting })).toBeDisabled();
    });

    it('resets the button when Back restores the page from the back/forward cache', async () => {
      const user = userEvent.setup();
      getConfig.mockResolvedValue(GOOGLE);
      renderSignIn();
      await user.click(await screen.findByRole('button', { name: 'Continue with Google' }));

      act(() => {
        window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: true }));
      });

      expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeEnabled();
    });

    it('keeps Redirecting… on a normal page show', async () => {
      const user = userEvent.setup();
      getConfig.mockResolvedValue(GOOGLE);
      renderSignIn();
      await user.click(await screen.findByRole('button', { name: 'Continue with Google' }));

      act(() => {
        window.dispatchEvent(Object.assign(new Event('pageshow'), { persisted: false }));
      });

      expect(screen.getByRole('button', { name: AUTH_COPY.signIn.redirecting })).toBeDisabled();
    });
  });

  describe('callback errors', () => {
    it.each([
      ['cancelled', 'Sign-in was cancelled.'],
      ['email', 'Your account has no verified email address.'],
      ['config', "Sign-in isn't set up correctly. Ask your administrator to check the OAuth settings."],
      ['state', SIGN_IN_FALLBACK_ERROR],
      ['provider', SIGN_IN_FALLBACK_ERROR],
      ['something-else', SIGN_IN_FALLBACK_ERROR],
      ['constructor', SIGN_IN_FALLBACK_ERROR],
    ])('shows the banner for ?error=%s and removes the parameter', async (error, bannerText) => {
      getConfig.mockResolvedValue(GOOGLE);
      renderSignIn({ path: `/sign-in?error=${error}` });

      expect(await screen.findByRole('alert')).toHaveTextContent(bannerText);
      await waitFor(() => expect(screen.getByTestId('current-search')).toHaveTextContent(''));
    });

    it('never displays the parameter value', async () => {
      const injected = '<img src=x onerror=alert(1)>';
      renderSignIn({ path: `/sign-in?error=${encodeURIComponent(injected)}` });

      expect(await screen.findByRole('alert')).toHaveTextContent(SIGN_IN_FALLBACK_ERROR);
      expect(screen.queryByText(injected, { exact: false })).not.toBeInTheDocument();
    });
  });
});
