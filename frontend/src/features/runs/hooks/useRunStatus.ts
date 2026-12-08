import { POLLED_STATUSES, STATUS_POLL_MS } from '../constants';
import { runsApi } from '../api/runsApi';

/** The run's status, polled while the backend is working on it. */
export function useRunStatus(runId: string) {
  const { data } = runsApi.endpoints.getRunStatus.useQueryState(runId);
  const isWorking = data !== undefined && POLLED_STATUSES.includes(data.status);
  return runsApi.useGetRunStatusQuery(runId, { pollingInterval: isWorking ? STATUS_POLL_MS : 0 });
}
