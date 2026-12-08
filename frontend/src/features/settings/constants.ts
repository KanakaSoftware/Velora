import type { StorageProvider } from '@/types/api';
import type { ConfirmCopy } from './types';

/** Settings copy and limits (settings spec). Copy marked "proposed" in the spec still needs confirming. */

export const PORT_MIN = 1;
export const PORT_MAX = 65_535;
export const MODEL_NAME_MAX_LENGTH = 200;
export const HTTP_URL_PREFIXES = ['http://', 'https://'] as const;

/** How the backend shows a saved password inside a URL (`URL_PASSWORD_MASK`). */
export const URL_PASSWORD_MASK = '***';
/** Pydantic's prefix on errors from a validator that checks more than one field. */
export const VALUE_ERROR_PREFIX = 'Value error, ';
/** A secret's placeholder dot run; `last4` follows it when the backend sends one. */
export const SECRET_DOTS = '••••';

/** The storage card's choice: the local folder or a cloud provider. */
export const LOCAL_STORAGE = 'local';
export type StorageChoice = typeof LOCAL_STORAGE | StorageProvider;

/** Where local storage keeps files, the same in Docker and without it. */
export const LOCAL_STORAGE_LABEL = 'Local folder (backend/data)';

/** Fields that tell storages apart; a change to any of them warns first. */
export const STORAGE_LOCATION_FIELDS: Record<StorageChoice, readonly string[]> = {
  local: [],
  gcs: ['url'],
  s3: ['url', 'region'],
  s3_compatible: ['url', 'region', 'endpoint'],
  azure: ['url', 'account'],
};

export const SETTINGS_COPY = {
  title: 'Settings',
  intro: 'Start with the database. The AI model and storage settings are saved in it.',
  notSet: 'Not set',
  connectionUrl: 'connection URL',
  /** A saved section in its card's header, e.g. `PostgreSQL · db.internal:5432/velora`. */
  summary: (choice: string, detail: string) => `${choice} · ${detail}`,
  loadFailed: 'Could not load the settings.',
  retry: 'Retry',
  managed: 'Managed by the server config.',
  needsDatabase: 'Attach your database first.',
  unreadable: "The saved key can't be read. Enter it again.",
  defaultStorage: `Default: ${LOCAL_STORAGE_LABEL}`,
  edit: 'Edit',
  test: 'Test connection',
  save: 'Save',
  saving: 'Saving…',
  testOk: 'Connection works.',
  saved: 'Saved.',
  secretHint: 'Leave empty to keep the saved value.',
  requestFailed: 'Could not reach the backend. Please try again.',
  cancel: 'Cancel',
  openSettings: 'Open Settings',
} as const;

export const FIELD_CHECK_COPY = {
  required: (label: string) => `${label} is required.`,
  port: `Use a number from ${PORT_MIN} to ${PORT_MAX}.`,
  httpUrl: 'Start with http:// or https://.',
  prefix: (prefix: string) => `Start with ${prefix}.`,
  providerModel: 'Use the form provider/model.',
} as const;

export const CHANGE_DATABASE_COPY: ConfirmCopy = {
  title: 'Change the database?',
  text:
    "Your projects, runs, chats and task cards stay in the current database and won't appear after the change. " +
    "They aren't deleted: changing back to the current database shows them again. A database you haven't used " +
    "before has no AI model or storage settings for you, so you'll set them again after the change.",
  confirm: 'Change database',
};

export const SWITCH_STORAGE_COPY: ConfirmCopy = {
  title: 'Switch storage?',
  text: "Documents saved before this change won't open after you switch. Files are not moved.",
  confirm: 'Switch storage',
};

/** Why an action that starts a run or a step is blocked, checked in this order. */
export const RUN_BLOCK_COPY = {
  databaseRequired: 'Attach your database in Settings.',
  /** Used only when `database_unreachable` comes without its `detail` */
  databaseUnreachable: "Couldn't reach your database. Check it in Settings.",
  modelNotSet: 'No AI model is set. Set one in Settings.',
  modelKeyUnreadable: "The saved API key can't be read. Enter it again in Settings.",
  storageKeyUnreadable: "The saved storage key can't be read. Enter it again in Settings.",
} as const;
