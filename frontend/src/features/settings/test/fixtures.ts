import type { DatabaseSection, ModelSection, SettingsOut, StorageSection } from '@/types/api';

/** Settings sections shaped as `GET /v1/settings` returns them. */

export const MANAGED = { managed_by_config: true } as const;
export const NEEDS_DATABASE = { needs_database: true } as const;

export const SAVED_POSTGRES: DatabaseSection = {
  managed_by_config: false,
  kind: 'postgresql',
  host: 'db.internal',
  port: 5432,
  database: 'velora',
  username: 'accel',
  password: { set: true, last4: null },
};

export const NO_DATABASE: DatabaseSection = { managed_by_config: false, configured: false };

export const UNREADABLE_DATABASE_ERROR = "The saved database can't be read. Enter it again in Settings.";
export const CONNECTION_ERROR =
  "Couldn't reach db.internal:5432. Check the host and port, and that the database is running.";

/** The server's key changed, so the saved details can't be decrypted. */
export const UNREADABLE_DATABASE: DatabaseSection = {
  managed_by_config: false,
  configured: true,
  readable: false,
  error: UNREADABLE_DATABASE_ERROR,
};

/** Saved, but the backend can't connect to it. */
export const DATABASE_WITH_ERROR: DatabaseSection = { ...SAVED_POSTGRES, error: CONNECTION_ERROR };

export const SAVED_OPENAI: ModelSection = {
  managed_by_config: false,
  configured: true,
  readable: true,
  provider: 'openai',
  model: 'gpt-4.1',
  api_base: null,
  api_key: { set: true, last4: '3f9a' },
};

export const NO_MODEL: ModelSection = { managed_by_config: false, configured: false };

export const DEFAULT_STORAGE: StorageSection = {
  managed_by_config: false,
  is_default: true,
  type: 'local',
};

export const SAVED_S3: StorageSection = {
  managed_by_config: false,
  is_default: false,
  readable: true,
  type: 'cloud',
  provider: 's3',
  url: 's3://docs',
  region: 'eu-west-1',
  access_key_id: 'AKIAEXAMPLE',
  secret_access_key: { set: true, last4: 'x9Qz' },
};

export const READY_SETTINGS: SettingsOut = { database: SAVED_POSTGRES, model: SAVED_OPENAI, storage: DEFAULT_STORAGE };
