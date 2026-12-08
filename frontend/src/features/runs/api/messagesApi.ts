import { baseApi, LIST_TAG_ID } from '@/api/baseApi';
import { API_PATHS } from '@/api/paths';
import type { MessagesOut, RunMessageResponse, SendMessageBody } from '@/types/api';
import { runsApi } from './runsApi';

function toFormData({ files = [], ...fields }: SendMessageBody): FormData {
  const form = new FormData();
  Object.entries(fields)
    .filter(([, value]) => value !== undefined)
    .forEach(([name, value]) => form.append(name, String(value)));
  files.forEach((file) => form.append('files', file));
  return form;
}

export const messagesApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getMessages: build.query<MessagesOut, string>({
      query: (runId) => API_PATHS.runMessages(runId),
      providesTags: (_result, _error, runId) => [{ type: 'Messages', id: runId }],
    }),
    sendMessage: build.mutation<RunMessageResponse, { runId: string; body: SendMessageBody }>({
      query: ({ runId, body }) => ({ url: API_PATHS.runMessages(runId), method: 'POST', body: toFormData(body) }),
      invalidatesTags: (_result, _error, { runId }) => [
        { type: 'Run', id: runId },
        { type: 'Messages', id: runId },
        { type: 'Project', id: LIST_TAG_ID },
      ],
      // Moves the cached status on, so polling starts when the run is generating.
      async onQueryStarted({ runId }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(
            runsApi.util.updateQueryData('getRunStatus', runId, (status) => {
              Object.assign(status, { status: data.status, stage_no: data.stage_no, question: data.question });
            }),
          );
        } catch {
          // The failed send is already in the mutation's own error state.
        }
      },
    }),
  }),
});

export const { useGetMessagesQuery, useSendMessageMutation } = messagesApi;
