import { errorDetail, UNPROCESSABLE_STATUS } from '@/api/errorDetail';

export interface UnprocessableError {
  status: number;
  data: { detail: string };
}

/** A 422 whose `detail` is a message, e.g. a repository the backend couldn't read. */
export function isUnprocessable(error: unknown): error is UnprocessableError {
  return errorDetail(error, UNPROCESSABLE_STATUS) !== undefined;
}
