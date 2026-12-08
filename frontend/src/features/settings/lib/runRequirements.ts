import type { SettingsOut, SetupOut } from '@/types/api';
import { RUN_BLOCK_COPY } from '../constants';
import { configuredSection } from './sections';

/** Whether actions that start a run or a step are blocked, and why; `reason` is `null` while loading. */
export interface RunRequirement {
  blocked: boolean;
  reason: string | null;
}

export const NOT_BLOCKED: RunRequirement = { blocked: false, reason: null };
const LOADING: RunRequirement = { blocked: true, reason: null };

/** The first missing setting: the database, then the model, then the storage; a section set in `.env` counts as set. */
export function runBlockReason(setup: SetupOut, settings: SettingsOut): string | null {
  if (setup.state === 'database_required') return RUN_BLOCK_COPY.databaseRequired;
  if (setup.state === 'database_unreachable') return setup.detail ?? RUN_BLOCK_COPY.databaseUnreachable;
  const model = configuredSection(settings.model);
  if (model && model.configured === false) return RUN_BLOCK_COPY.modelNotSet;
  if (model && model.readable === false) return RUN_BLOCK_COPY.modelKeyUnreadable;
  if (configuredSection(settings.storage)?.readable === false) return RUN_BLOCK_COPY.storageKeyUnreadable;
  return null;
}

interface Input {
  setup?: SetupOut;
  settings?: SettingsOut;
  /** Either query failed: nothing is blocked, and the backend's 409 still stops the action. */
  failed: boolean;
}

export function runRequirement({ setup, settings, failed }: Input): RunRequirement {
  if (failed) return NOT_BLOCKED;
  if (!setup || !settings) return LOADING;
  const reason = runBlockReason(setup, settings);
  return reason ? { blocked: true, reason } : NOT_BLOCKED;
}
