import { MODEL_ERROR_CODES, type ChatEntry, type ErrorCode, type ModelErrorCode } from '@/types/api';

/** The run's latest `error` entry: its text is what a failure banner shows, never `run.error`. */
export function latestError(messages: readonly ChatEntry[]): ChatEntry | null {
  return messages.filter(({ kind }) => kind === 'error').at(-1) ?? null;
}

/** A failure the AI model caused, which Settings can fix. */
export function isModelErrorCode(code: ErrorCode | undefined): code is ModelErrorCode {
  return MODEL_ERROR_CODES.some((modelCode) => modelCode === code);
}
