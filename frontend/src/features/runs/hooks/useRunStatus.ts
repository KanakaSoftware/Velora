import { skipToken } from '@reduxjs/toolkit/query/react';
import { POLLED_STATUSES, STATUS_POLL_MS } from '../constants';
import { runsApi } from '../api/runsApi';

/** The run's status, polled until it first loads and while the backend is working on the run. */
export function useRunStatus(runId: string | typeof skipToken) {
  const { data } = runsApi.endpoints.getRunStatus.useQueryState(runId);
  const isWorking = data === undefined || POLLED_STATUSES.includes(data.status);
  return runsApi.useGetRunStatusQuery(runId, { pollingInterval: isWorking ? STATUS_POLL_MS : 0 });
}
