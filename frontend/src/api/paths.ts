import type { SettingsSectionName } from '@/types/api';

const V1 = '/v1';
const AUTH = `${V1}/auth`;

/** Backend paths, relative to `API_BASE_URL`. */
export const API_PATHS = {
  projects: () => `${V1}/projects`,
  project: (projectId: string) => `${V1}/projects/${projectId}`,
  projectRuns: (projectId: string) => `${V1}/projects/${projectId}/runs`,
  run: (runId: string) => `${V1}/runs/${runId}`,
  runStatus: (runId: string) => `${V1}/runs/${runId}/status`,
  runMessages: (runId: string) => `${V1}/runs/${runId}/messages`,
  runDocuments: (runId: string) => `${V1}/runs/${runId}/documents`,
  runDocument: (runId: string, doc: string) => `${V1}/runs/${runId}/documents/${doc}`,
  runTasks: (runId: string) => `${V1}/runs/${runId}/tasks`,
  runTasksGenerate: (runId: string) => `${V1}/runs/${runId}/tasks/generate`,
  runTasksFinalize: (runId: string) => `${V1}/runs/${runId}/tasks/finalize`,
  runSections: (runId: string) => `${V1}/runs/${runId}/sections`,
  task: (taskId: string) => `${V1}/tasks/${taskId}`,
  taskStatus: (taskId: string) => `${V1}/tasks/${taskId}/status`,
  setup: () => `${V1}/setup`,
  settings: () => `${V1}/settings`,
  settingsSection: (section: SettingsSectionName) => `${V1}/settings/${section}`,
  settingsTest: (section: SettingsSectionName) => `${V1}/settings/${section}/test`,
  authConfig: () => `${AUTH}/config`,
  authLogin: () => `${AUTH}/login`,
  authOAuthStart: () => `${AUTH}/oauth/start`,
  authExchange: () => `${AUTH}/exchange`,
  authRefresh: () => `${AUTH}/refresh`,
  authLogout: () => `${AUTH}/logout`,
} as const;
