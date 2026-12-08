import type { RunStage } from '@/types/api';

/** Route segments. Run stage segments are the `RunStage` values themselves. */
export const ROUTE_SEGMENTS = {
  root: '/',
  signIn: 'sign-in',
  authComplete: 'auth/complete',
  app: 'app',
  projects: 'projects',
  runs: 'runs',
  newRun: 'new',
  settings: 'settings',
} as const;

export const DELIVERY_VIEWS = ['plan', 'board'] as const;
export type DeliveryView = (typeof DELIVERY_VIEWS)[number];

/** URL query keys. */
export const QUERY_KEYS = {
  file: 'file',
  epic: 'epic',
  item: 'item',
  changed: 'changed',
} as const;

/** Query keys the backend's OAuth redirects put on `/auth/complete` and `/sign-in`. */
export const AUTH_QUERY_KEYS = {
  code: 'code',
  error: 'error',
} as const;

export const ROUTE_PARAMS = {
  projectId: 'projectId',
  runId: 'runId',
} as const;

const ROOT = ROUTE_SEGMENTS.root;
const SIGN_IN = `/${ROUTE_SEGMENTS.signIn}`;
const AUTH_COMPLETE = `/${ROUTE_SEGMENTS.authComplete}`;
const APP = `/${ROUTE_SEGMENTS.app}`;
const PROJECTS = `${APP}/${ROUTE_SEGMENTS.projects}`;
const SETTINGS = `${APP}/${ROUTE_SEGMENTS.settings}`;

/** Patterns for `AppRoutes` and `useMatch`. */
export const ROUTE_PATTERNS = {
  root: ROOT,
  signIn: SIGN_IN,
  authComplete: AUTH_COMPLETE,
  home: APP,
  projects: PROJECTS,
  project: `${PROJECTS}/:${ROUTE_PARAMS.projectId}`,
  newRun: `${PROJECTS}/:${ROUTE_PARAMS.projectId}/${ROUTE_SEGMENTS.runs}/${ROUTE_SEGMENTS.newRun}`,
  run: `${PROJECTS}/:${ROUTE_PARAMS.projectId}/${ROUTE_SEGMENTS.runs}/:${ROUTE_PARAMS.runId}`,
  settings: SETTINGS,
} as const;

function segment(id: string): string {
  return encodeURIComponent(id);
}

/** Path builders. Components never concatenate path strings. */
export const routes = {
  root: () => ROOT,
  /** With `error`, the sign-in page shows that case's banner. */
  signIn: (error?: string) =>
    error ? `${SIGN_IN}?${new URLSearchParams({ [AUTH_QUERY_KEYS.error]: error })}` : SIGN_IN,
  authComplete: () => AUTH_COMPLETE,
  home: () => APP,
  projects: () => PROJECTS,
  project: (projectId: string) => `${PROJECTS}/${segment(projectId)}`,
  newRun: (projectId: string) => `${routes.project(projectId)}/${ROUTE_SEGMENTS.runs}/${ROUTE_SEGMENTS.newRun}`,
  run: (projectId: string, runId: string) => `${routes.project(projectId)}/${ROUTE_SEGMENTS.runs}/${segment(runId)}`,
  runStage: (projectId: string, runId: string, stage: RunStage) => `${routes.run(projectId, runId)}/${stage}`,
  deliveryView: (projectId: string, runId: string, view: DeliveryView) =>
    `${routes.runStage(projectId, runId, 'delivery')}/${view}`,
  settings: () => SETTINGS,
};
