// Response and request shapes of the backend API, field for field.

export const PROJECT_STATUSES = ['draft', 'clarifying', 'in_progress', 'ready'] as const;
export const RUN_STATUSES = [
  'created', 'qna_running', 'qna_waiting', 'generating_spec', 'spec_ready',
  'generating_tasks', 'tasks_draft', 'tasks_finalized', 'failed',
] as const;
export const RUN_STAGES = ['setup', 'questions', 'specs', 'delivery'] as const; // frontend stages
export const STAGE_STATES = ['todo', 'current', 'waiting', 'done'] as const;
export const CHAT_KINDS = ['request', 'question', 'answer', 'reply', 'feedback', 'output', 'error'] as const;
/** What a question turn asks a normal question, or a check of one value. */
export const QUESTION_KIND_DETAILS = ['question', 'permission', 'confirm_value', 'conflict'] as const;
/** How one value from a reply was saved*/
export const SAVED_STATUSES = ['answered', 'assumption_confirmed', 'out_of_scope'] as const;
/** Why a reply saved nothing */
export const NOT_SAVED_REASONS = [
  'question', 'conflict', 'awaiting_permission', 'declined', 'invalid', 'unclear',
] as const;
export const PLAN_LEVELS = ['epic', 'story', 'task', 'subtask'] as const;
export const BOARD_STATUSES = ['backlog', 'to_do', 'in_progress', 'in_review', 'done'] as const;
/** A task's or sub-task's kind of work. */
export const TASK_TYPES = [
  'frontend', 'backend', 'database', 'api', 'security', 'qa', 'devops', 'documentation',
] as const;
/** An item's priority, highest first. */
export const PRIORITIES = ['highest', 'high', 'medium', 'low', 'lowest'] as const;

export type ProjectStatus = (typeof PROJECT_STATUSES)[number];
export type RunStatus = (typeof RUN_STATUSES)[number];
export type RunStage = (typeof RUN_STAGES)[number];
export type StageState = (typeof STAGE_STATES)[number];
export type ChatKind = (typeof CHAT_KINDS)[number];
export type QuestionKindDetail = (typeof QUESTION_KIND_DETAILS)[number];
export type SavedStatus = (typeof SAVED_STATUSES)[number];
export type NotSavedReason = (typeof NOT_SAVED_REASONS)[number];
export type PlanLevel = (typeof PLAN_LEVELS)[number];
export type BoardStatus = (typeof BOARD_STATUSES)[number];
export type TaskType = (typeof TASK_TYPES)[number];
export type Priority = (typeof PRIORITIES)[number];
export type TaskListKind = 'draft' | 'final';

export type FailedStep = 'qna' | 'spec';
export type StepKey = 'setup' | 'qna' | 'specs' | 'tasks';
export type StepState = 'not_started' | 'current' | 'done';
export type ChatRole = 'user' | 'ai' | 'system';
/** Codes that mean the AI model failed; `files_unreadable`: it couldn't read the uploaded files. */
export const MODEL_ERROR_CODES = ['model_error', 'model_output_error', 'files_unreadable'] as const;
export type ModelErrorCode = (typeof MODEL_ERROR_CODES)[number];
export type ErrorCode = 'qna_failed' | 'spec_failed' | 'interrupted' | 'tasks_failed' | ModelErrorCode;
export type NeedsAttentionReason = 'failed' | 'waiting_for_answer' | 'task_draft';

/** ISO date, `YYYY-MM-DD`. */
export type IsoDate = string;
/** ISO 8601 UTC timestamp. */
export type IsoTimestamp = string;

export interface RunStep {
  key: StepKey;
  name: string;
  state: StepState;
  progress: string;
}

export interface LatestRun {
  run_id: string;
  run_number: number;
  status: RunStatus;
  steps: RunStep[];
  /** Ready-made, e.g. `due 11/30`, `starts 12/01`, `not started`. */
  date_line: string;
}

export interface ProjectOut {
  id: string;
  name: string;
  description: string | null;
  status: ProjectStatus;
  run_count: number;
  latest_run: LatestRun | null;
  created_at: IsoTimestamp;
  updated_at: IsoTimestamp;
}

export interface NeedsAttentionItem {
  project_id: string;
  project_name: string;
  run_id: string;
  run_number: number;
  reason: NeedsAttentionReason;
  text: string;
}

export interface ProjectListOut {
  projects: ProjectOut[];
  needs_attention: NeedsAttentionItem[];
}

export interface RunOut {
  run_id: string;
  project_id: string;
  run_number: number;
  note: string | null;
  /** `null` until the first message sets the dates. */
  start_date: IsoDate | null;
  target_end_date: IsoDate | null;
  /** Hours one story point means. */
  hours_per_point: number;
  status: RunStatus;
  current_stage_no: number;
  failed_step: FailedStep | null;
  error: string | null;
  steps: RunStep[];
  created_at: IsoTimestamp;
  updated_at: IsoTimestamp;
  // Document versions the task lists were built from.
  task_source_versions: Record<string, number> | null;
  final_source_versions: Record<string, number> | null;
  draft_list_no: number | null;
  final_list_no: number | null;
  schedule_overflow: boolean;
  tasks_finalized_at: IsoTimestamp | null;
  specs_changed_since_tasks: boolean;
}

export interface RunListOut {
  runs: RunOut[];
}

export interface ChatAttachment {
  name: string;
}

export interface ChatDocumentRef {
  doc: string;
  version: number;
}

/** One value an answer saved; `value` is empty for `out_of_scope`*/
export interface SavedItem {
  topic: string;
  value: string;
  status: SavedStatus;
}

/**
 * A chat entry: common fields, plus extras present only for some kinds.
 */
export interface ChatEntry {
  seq: number;
  stage_no: number;
  role: ChatRole;
  kind: ChatKind;
  content: string;
  created_at: IsoTimestamp;
  attachments?: ChatAttachment[];
  /** Documents whose pictures the model couldn't read. */
  unread_images?: string[];
  repo_url?: string;
  repo_branch?: string;
  recommendation?: string;
  is_final_check?: boolean;
  kind_detail?: QuestionKindDetail;
  status?: 'saved' | 'not_saved';
  saved?: SavedItem[];
  not_saved_reason?: NotSavedReason | null;
  stopped_questions?: boolean;
  documents?: ChatDocumentRef[];
  error_code?: ErrorCode;
  task_count?: number;
  missing_items?: string[];
}

export interface MessagesOut {
  run_id: string;
  current_stage_no: number;
  messages: ChatEntry[];
}

export interface RunMessageResponse {
  run_id: string;
  status: RunStatus;
  stage_no: number;
  question: ChatEntry | null;
}

export interface RunStatusDocument {
  doc: string;
  version: number;
  stage_no: number;
}

export interface RunStatusOut {
  run_id: string;
  status: RunStatus;
  stage_no: number;
  active_agent: string | null;
  question: ChatEntry | null;
  documents: RunStatusDocument[];
  error: string | null;
}

export interface DocumentVersion {
  version: number;
  stage_no: number;
  created_at: IsoTimestamp;
}

export interface DocumentSummary {
  doc: string;
  display_name: string;
  file_name: string;
  latest_version: number;
  versions: DocumentVersion[];
}

export interface DocumentsOut {
  documents: DocumentSummary[];
}

/** Optional body of `POST /runs/{run_id}/tasks/generate`. */
export interface GenerateTasksBody {
  confirm?: boolean;
}

/** 202 response of `POST /runs/{run_id}/tasks/generate`. */
export interface GenerateTasksOut {
  run_id: string;
  status: RunStatus;
  list_no: number;
}

/** A work item. Only the fields the frontend uses. */
export interface TaskOut {
  id: string;
  run_id: string;
  list_no: number;
  parent_id: string | null;
  item_type: PlanLevel;
  /** E.g. `US-03`. */
  item_key: string;
  title: string;
  description: string | null;
  /** Tasks and sub-tasks only. */
  type: TaskType | null;
  /** Stories only: `persona`, `narrative` ("As a …, I want …, so that …") and `linked_br` (`BR-01`). */
  persona: string | null;
  narrative: string | null;
  linked_br: string | null;
  priority: Priority | null;
  acceptance_criteria: string[];
  /** Section ids, e.g. `specification#States`. */
  spec_refs: string[];
  /** Task ids. */
  depends_on: string[];
  /** Story points; read only on items with no children. */
  estimate: number | null;
  /** `null` for epics. */
  status: BoardStatus | null;
  position: number;
  is_edited: boolean;
  stale: boolean;
}

/** `GET /runs/{run_id}/tasks` and `POST …/tasks/finalize`. */
export interface TaskListOut {
  run_id: string;
  list: TaskListKind;
  list_no: number;
  source_versions: Record<string, number>;
  specs_changed_since_tasks: boolean;
  /** Flat and depth-first; nested by `parent_id` on the client. */
  tasks: TaskOut[];
}

/** Proposed `PATCH /tasks/{task_id}` fields used by Plan review. */
export interface UpdateTaskBody {
  title?: string;
  description?: string | null;
  type?: TaskType | null;
  persona?: string | null;
  narrative?: string | null;
  linked_br?: string | null;
  priority?: Priority | null;
  acceptance_criteria?: string[];
  estimate?: number;
  parent_id?: string;
  position?: number;
}

export interface TaskKeyRef {
  id: string;
  item_key: string;
}

/** `DELETE /tasks/{task_id}`. */
export interface DeleteTaskOut {
  deleted: TaskKeyRef[];
  unlinked: (TaskKeyRef & { title: string })[];
}

/** A spec section. */
export interface SectionOut {
  id: string;
  doc: string;
  version: number;
  heading: string;
  level: number;
}

export interface SectionsOut {
  source_versions: Record<string, number>;
  sections: SectionOut[];
}

export interface CreateProjectBody {
  name: string;
  description?: string;
}

export interface UpdateProjectBody {
  name?: string;
  description?: string | null;
}

/** `PATCH /runs/{run_id}`. */
export interface UpdateRunBody {
  note?: string;
  start_date?: IsoDate;
  target_end_date?: IsoDate;
  hours_per_point?: number;
}

/** Multipart fields of `POST /runs/{run_id}/messages`. The dates and note go only with the first message. */
export interface SendMessageBody {
  start_date?: IsoDate;
  target_end_date?: IsoDate;
  note?: string;
  hours_per_point?: number;
  message?: string;
  files?: File[];
  repo_url?: string;
  repo_branch?: string;
  repo_token?: string;
  answer?: string;
  feedback?: string;
}

// Setup state and Settings (app/schemas/settings.py, app/services/settings.py).

export const SETUP_STATES = ['database_required', 'database_unreachable', 'ready'] as const;
export const SETTINGS_SECTIONS = ['database', 'model', 'storage'] as const;
export const DATABASE_KINDS = ['postgresql', 'mysql', 'sqlite', 'mssql', 'oracle', 'url'] as const;
export const PROVIDERS = ['gemini', 'anthropic', 'openai', 'openrouter', 'openai_compatible', 'ollama', 'other'] as const;
export const STORAGE_TYPES = ['local', 'cloud'] as const;
/** The cloud provider the backend derives from the storage URL. */
export const STORAGE_PROVIDERS = ['gcs', 's3', 's3_compatible', 'azure'] as const;

export type SetupState = (typeof SETUP_STATES)[number];
export type SettingsSectionName = (typeof SETTINGS_SECTIONS)[number];
export type DatabaseKind = (typeof DATABASE_KINDS)[number];
export type Provider = (typeof PROVIDERS)[number];
export type StorageType = (typeof STORAGE_TYPES)[number];
export type StorageProvider = (typeof STORAGE_PROVIDERS)[number];

/** The caller's own state. */
export interface SetupOut {
  state: SetupState;
  /** A message for the user; only with `database_unreachable`. */
  detail?: string;
}

/** How a saved secret is shown; `last4` is `null` for passwords and the service-account JSON. */
export interface SecretOut {
  set: boolean;
  last4: string | null;
}

/** Set in `.env`: the backend sends nothing else. */
export interface ManagedSection {
  managed_by_config: true;
}

/** Model and storage in setup mode: they are stored in the database. */
export interface NeedsDatabaseSection {
  needs_database: true;
}

/** A section's fields by name: plain values, `SecretOut` for secrets, and Ollama's `warnings` on a save. */
export type SectionFieldValue = string | number | boolean | null | SecretOut | string[];

export interface ConfiguredSection {
  managed_by_config: false;
  /** Present only when something is saved; `false` when its secrets can't be decrypted. */
  readable?: boolean;
  [field: string]: SectionFieldValue | undefined;
}

/**
 * A saved database has a `kind`; with none saved, the section is `{ managed_by_config: false, configured: false }`.
 * One that can't be read is `{ configured: true, readable: false, error }`, with no `kind`.
 */
export interface DatabaseSection extends ConfiguredSection {
  kind?: DatabaseKind;
  configured?: boolean;
  /** Why the saved database can't be used, shown at the top of the card. */
  error?: string;
}

export interface ModelSection extends ConfiguredSection {
  configured: boolean;
  provider?: Provider;
}

export interface StorageSection extends ConfiguredSection {
  /** `true` for local storage (saved or not): files go to the server's data folder. */
  is_default: boolean;
  type: StorageType;
  /** Cloud storage only, with its `url`. */
  provider?: StorageProvider;
}

export interface SettingsOut {
  database: ManagedSection | DatabaseSection;
  model: ManagedSection | NeedsDatabaseSection | ModelSection;
  storage: ManagedSection | NeedsDatabaseSection | StorageSection;
}

export type SettingsSectionOut = SettingsOut[SettingsSectionName];

/** Body of a test or save: the kind, provider or type plus that choice's fields. Empty secrets are left out. */
export type SettingsBody = Record<string, string | number>;

export interface ConnectionTestOut {
  ok: boolean;
  /** Secrets masked by the backend. */
  error?: string;
  /** Ollama only: the model works but is likely to fail runs. */
  warnings?: string[];
}

export interface DatabaseSavedOut {
  state: 'ready';
}

export type AuthProvider = 'single' | 'oauth';

/** `GET /v1/auth/config`: which sign-in the page shows */
export interface AuthConfigOut {
  provider: AuthProvider;
  /** The name on the OAuth button, e.g. "Google"; `null` for the generic label. */
  provider_name: string | null;
}

/** The body of a successful login, exchange or refresh. */
export interface TokenOut {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  email: string;
}
