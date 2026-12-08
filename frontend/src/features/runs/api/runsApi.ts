import { baseApi, LIST_TAG_ID } from '@/api/baseApi';
import { API_PATHS } from '@/api/paths';
import type { RunOut, RunStatusOut, UpdateRunBody } from '@/types/api';
import { changedDocs } from '../lib/statusDocuments';
import { documentTags } from './documentsApi';

/** Tags refetched when a run's status changes, plus the projects list it shows in. */
function runDataTags(runId: string) {
  return [
    ...(['Run', 'Messages', 'Documents', 'Tasks'] as const).map((type) => ({ type, id: runId })),
    { type: 'Project' as const, id: LIST_TAG_ID },
  ];
}

export const runsApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getRun: build.query<RunOut, string>({
      query: (runId) => API_PATHS.run(runId),
      providesTags: (_result, _error, runId) => [{ type: 'Run', id: runId }],
    }),
    // Proposed endpoint.
    updateRun: build.mutation<RunOut, { runId: string; body: UpdateRunBody }>({
      query: ({ runId, body }) => ({ url: API_PATHS.run(runId), method: 'PATCH', body }),
      invalidatesTags: (_result, _error, { runId }) => [
        { type: 'Run', id: runId },
        { type: 'Project', id: LIST_TAG_ID },
      ],
    }),
    // Provides no tag: it would refetch itself on every change it reports. A sent message patches it instead.
    getRunStatus: build.query<RunStatusOut, string>({
      query: (runId) => API_PATHS.runStatus(runId),
      async onQueryStarted(runId, { dispatch, getState, queryFulfilled }) {
        const previous = runsApi.endpoints.getRunStatus.select(runId)(getState()).data;
        let data: RunStatusOut;
        try {
          ({ data } = await queryFulfilled);
        } catch {
          // The failed request is already in the query's own error state.
          return;
        }
        if (previous === undefined) return;
        if (previous.status !== data.status) {
          dispatch(baseApi.util.invalidateTags(runDataTags(runId)));
          return;
        }
        // Docs gained a version mid-generation: refetch the list and those docs only.
        const changed = changedDocs(previous.documents, data.documents);
        if (changed.length > 0) dispatch(baseApi.util.invalidateTags(documentTags(runId, changed)));
      },
    }),
  }),
});

export const { useGetRunQuery, useUpdateRunMutation, useGetRunStatusQuery } = runsApi;
