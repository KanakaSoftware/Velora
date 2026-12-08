import { TOO_MANY_REQUESTS_STATUS, UNAUTHORIZED_STATUS } from '@/api/errorDetail';
import { APP_NAME } from '@/constants/app';

export const AUTH_COPY = {
  emailLabel: 'Work email',
  passwordLabel: 'Password',
  signIn: {
    eyebrow: 'WELCOME BACK',
    title: 'Sign in to your workspace',
    subline: 'Pick up where your runs left off.',
    submit: 'Sign in',
    submitting: 'Signing in…',
    continueWith: (providerName: string) => `Continue with ${providerName}`,
    continueWithSso: 'Continue with single sign-on',
    redirecting: 'Redirecting…',
    configLoadFailed: `Can't reach ${APP_NAME}. Check that the server is running.`,
    tryAgain: 'Try again',
  },
  complete: {
    signingIn: 'Signing you in…',
  },
} as const;

export const PANEL_EYEBROW = 'FOR PRODUCT MANAGERS';
export const PANEL_HEADLINE = 'Spend your time on the product, not the paperwork.';

export interface PanelRow {
  stage: string;
  oldWay: string;
  newWay: string;
}

export const PANEL_ROWS: PanelRow[] = [
  { stage: 'Requirements', oldWay: 'Chasing scattered notes', newWay: 'Every source in one place' },
  { stage: 'Clarification', oldWay: 'Gaps found in review', newWay: 'Gaps asked up front' },
  { stage: 'Specification', oldWay: 'Weeks of drafting', newWay: 'Complete specs in one run' },
  { stage: 'Planning', oldWay: 'Tickets by hand', newWay: 'A backlog to approve' },
  { stage: 'Change', oldWay: 'Re-reading every ticket', newWay: 'Affected items flagged' },
];

export const PANEL_FOOTER_ITEMS = ['Runs in your VPC', 'Local model'];

export const SIGN_IN_FALLBACK_ERROR = 'Sign in failed. Please try again.';

/** Banner text for a failed `POST /v1/auth/login`, by status; any other failure gets the fallback. */
export const SIGN_IN_STATUS_ERRORS: Readonly<Record<number, string>> = {
  [UNAUTHORIZED_STATUS]: "That email and password don't match.",
  [TOO_MANY_REQUESTS_STATUS]: 'Too many failed attempts. Try again in a few minutes.',
};

/**
 * Banner text for the OAuth callback's `?error=` cases; any other value gets the fallback. A `Map`, not
 * an object: the value comes from the URL, and keys such as `constructor` must not reach the prototype.
 */
export const CALLBACK_ERRORS: ReadonlyMap<string, string> = new Map([
  ['cancelled', 'Sign-in was cancelled.'],
  ['email', 'Your account has no verified email address.'],
  ['config', "Sign-in isn't set up correctly. Ask your administrator to check the OAuth settings."],
]);

/** The `?error=` case `/auth/complete` sends back when the code is missing or the exchange fails. */
export const EXCHANGE_FAILED_ERROR = 'provider';
