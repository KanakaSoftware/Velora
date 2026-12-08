import type { DatabaseKind, SettingsSectionName } from '@/types/api';
import { LOCAL_STORAGE, LOCAL_STORAGE_LABEL, MODEL_NAME_MAX_LENGTH } from './constants';
import type { ChoiceSpec, FieldSpec, SectionSpec } from './types';

/** The fields of each database kind, provider and storage type. */

type ServerKind = Extract<DatabaseKind, 'postgresql' | 'mysql' | 'mssql' | 'oracle'>;

/** The port the backend uses when Port is empty (`DATABASE_DRIVERS`). */
export const DATABASE_DEFAULT_PORTS: Record<ServerKind, number> = {
  postgresql: 5432,
  mysql: 3306,
  mssql: 1433,
  oracle: 1521,
};

const DATABASE_PASSWORD_HINT =
  'Leave empty to keep the saved password. If you change the host, port, database or username, type the password again.';

/** Host, port, database, username and password; the database is the "Service name" for Oracle. */
function serverFields(kind: ServerKind): FieldSpec[] {
  return [
    { name: 'host', label: 'Host', input: 'text', required: true, span: 4 },
    {
      name: 'port',
      label: 'Port',
      input: 'text',
      required: false,
      check: 'port',
      placeholder: String(DATABASE_DEFAULT_PORTS[kind]),
      span: 2,
      mono: true,
    },
    { name: 'database', label: kind === 'oracle' ? 'Service name' : 'Database', input: 'text', required: true },
    { name: 'username', label: 'Username', input: 'text', required: true, span: 3 },
    {
      name: 'password',
      label: 'Password',
      input: 'text',
      secret: true,
      required: false,
      requiredWhenUnreadable: true,
      hint: DATABASE_PASSWORD_HINT,
      span: 3,
    },
  ];
}

const DATABASE_CHOICES: ChoiceSpec[] = [
  { value: 'postgresql', label: 'PostgreSQL', fields: serverFields('postgresql') },
  { value: 'mysql', label: 'MySQL / MariaDB', fields: serverFields('mysql') },
  {
    value: 'sqlite',
    label: 'SQLite',
    fields: [
      // The backend keeps the file in its data folder and checks the name.
      { name: 'name', label: 'Database name', input: 'text', required: true, placeholder: 'velora', mono: true },
    ],
  },
  { value: 'mssql', label: 'SQL Server', fields: serverFields('mssql') },
  { value: 'oracle', label: 'Oracle', fields: serverFields('oracle') },
  {
    value: 'url',
    label: 'Other (connection URL)',
    fields: [
      {
        name: 'url',
        label: 'Connection URL',
        input: 'text',
        required: true,
        placeholder: 'postgresql+asyncpg://user:password@host:5432/db',
        mono: true,
      },
    ],
  },
];

const MODEL_FIELD: FieldSpec = {
  name: 'model',
  label: 'Model',
  input: 'text',
  required: true,
  placeholder: 'e.g. gpt-4.1, claude-sonnet-4-5, llama3.1:8b',
  maxLength: MODEL_NAME_MAX_LENGTH,
};

function apiKeyField(required: boolean): FieldSpec {
  return { name: 'api_key', label: 'API key', input: 'text', secret: true, required };
}

function baseUrlField(required: boolean, extra: Partial<FieldSpec> = {}): FieldSpec {
  return { name: 'api_base', label: 'Base URL', input: 'text', required, check: 'httpUrl', mono: true, ...extra };
}

/** The four hosted providers need only a model and a key. */
function keyedProvider(value: string, label: string): ChoiceSpec {
  return { value, label, fields: [MODEL_FIELD, apiKeyField(true)] };
}

const MODEL_CHOICES: ChoiceSpec[] = [
  keyedProvider('gemini', 'Gemini (API key)'),
  keyedProvider('anthropic', 'Anthropic'),
  keyedProvider('openai', 'OpenAI'),
  keyedProvider('openrouter', 'OpenRouter'),
  {
    value: 'openai_compatible',
    label: 'OpenAI-compatible server (vLLM, LM Studio…)',
    fields: [MODEL_FIELD, baseUrlField(true, { hint: 'Usually ends in /v1' }), apiKeyField(false)],
  },
  {
    value: 'ollama',
    label: 'Ollama',
    fields: [MODEL_FIELD, baseUrlField(true, { placeholder: 'http://localhost:11434' })],
  },
  {
    value: 'other',
    label: 'Other (LiteLLM)',
    fields: [{ ...MODEL_FIELD, check: 'providerModel', placeholder: 'provider/model' }, apiKeyField(false), baseUrlField(false)],
  },
];

/**
 * The bucket or container as a URL. Its scheme must match the provider: the backend derives the provider from
 * the URL, so `s3://` under Google Cloud Storage would be saved as S3.
 */
function storageUrlField(scheme: string, place: string): FieldSpec {
  return {
    name: 'url',
    label: 'Storage URL',
    input: 'text',
    required: true,
    prefix: scheme,
    placeholder: `${scheme}${place}`,
    mono: true,
  };
}

const S3_FIELDS: FieldSpec[] = [
  storageUrlField('s3://', 'bucket'),
  { name: 'region', label: 'Region', input: 'text', required: true, placeholder: 'us-east-1', span: 3 },
  { name: 'access_key_id', label: 'Access key ID', input: 'text', required: true, span: 3, mono: true },
  { name: 'secret_access_key', label: 'Secret access key', input: 'text', secret: true, required: true },
];

const STORAGE_CHOICES: ChoiceSpec[] = [
  // The backend's data folder; there is no path to choose.
  { value: LOCAL_STORAGE, label: LOCAL_STORAGE_LABEL, fields: [] },
  {
    value: 'gcs',
    label: 'Google Cloud Storage',
    fields: [
      storageUrlField('gs://', 'bucket'),
      {
        name: 'service_account_json',
        label: 'Service account JSON',
        input: 'textarea',
        secret: true,
        required: true,
        placeholder: 'Paste the file’s text',
      },
    ],
  },
  { value: 's3', label: 'Amazon S3', fields: S3_FIELDS },
  {
    value: 's3_compatible',
    label: 'S3-compatible (MinIO, R2…)',
    fields: [
      ...S3_FIELDS,
      { name: 'endpoint', label: 'Endpoint', input: 'text', required: true, check: 'httpUrl', placeholder: 'https://', mono: true },
    ],
  },
  {
    value: 'azure',
    label: 'Azure Blob Storage',
    fields: [
      storageUrlField('az://', 'container'),
      { name: 'account', label: 'Account', input: 'text', required: true },
      { name: 'account_key', label: 'Account key', input: 'text', secret: true, required: true },
    ],
  },
];

export const SECTION_SPECS: Record<SettingsSectionName, SectionSpec> = {
  database: {
    section: 'database',
    title: 'Database',
    hint: 'Your projects, runs and settings are kept in this database.',
    choiceKey: 'kind',
    choiceLabel: 'Kind',
    choices: DATABASE_CHOICES,
    // A different kind is a different connection, so the saved password no longer applies.
    secretsFollowChoice: true,
  },
  model: {
    section: 'model',
    title: 'AI model',
    hint: 'Runs use this model.',
    choiceKey: 'provider',
    choiceLabel: 'Provider',
    choices: MODEL_CHOICES,
    secretsFollowChoice: true,
  },
  storage: {
    section: 'storage',
    title: 'Storage',
    hint: 'Documents generated in your runs are saved here.',
    // The backend takes `type: local | cloud` and returns the cloud `provider`, so the choice is the provider.
    choiceKey: 'provider',
    choiceLabel: 'Type',
    choices: STORAGE_CHOICES,
    choiceBody: (choice) => ({ type: choice === LOCAL_STORAGE ? 'local' : 'cloud' }),
    secretsFollowChoice: false,
  },
};
