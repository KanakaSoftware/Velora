/** Browser storage keys. */
export const SIDEBAR_STORAGE_KEY = 'acc-sidebar';

/** Key of an unsent Pick my Brain answer. */
export const answerDraftKey = (runId: string, seq: number) => `acc-answer-draft:${runId}:${seq}`;
