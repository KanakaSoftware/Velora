import { MODEL_ERROR_CODES, type ChatEntry, type ErrorCode } from '@/types/api';

export const TASKS_FAILED_CODE: ErrorCode = 'tasks_failed';
/** A change dropped for its files, which says nothing about task generation. */
const FILES_UNREADABLE_CODE: ErrorCode = 'files_unreadable';
const FAILURE_CODES: readonly ErrorCode[] = [TASKS_FAILED_CODE, ...MODEL_ERROR_CODES];

/**
 * The entry of a task generation that failed with nothing produced since, or `null`. A failure
 * leaves the run's status as it was and only adds an `error` entry, so the latest output or error tells.
 * Task generation never fails the run, so on a `failed` run a model error belongs to Specs, not here.
 */
export function failedGeneration(messages: readonly ChatEntry[], runFailed: boolean): ChatEntry | null {
  const latest = messages
    .filter(({ kind, error_code }) => kind === 'output' || (kind === 'error' && error_code !== FILES_UNREADABLE_CODE))
    .at(-1);
  if (latest?.kind !== 'error' || !latest.error_code) return null;
  const failed = runFailed ? latest.error_code === TASKS_FAILED_CODE : FAILURE_CODES.includes(latest.error_code);
  return failed ? latest : null;
}
