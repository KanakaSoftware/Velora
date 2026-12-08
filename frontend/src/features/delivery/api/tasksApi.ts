import { baseApi, LIST_TAG_ID } from '@/api/baseApi';
import { API_PATHS } from '@/api/paths';
import { runsApi } from '@/features/runs/api/runsApi';
import type {
  BoardStatus,
  DeleteTaskOut,
  GenerateTasksBody,
  GenerateTasksOut,
  RunStatus,
  SectionsOut,
  TaskListKind,
  TaskListOut,
  TaskOut,
  UpdateTaskBody,
} from '@/types/api';

export interface TaskListArgs {
  runId: string;
  list: TaskListKind;
}

const RUN_LIST_TAGS = (runId: string) => [
  { type: 'Run' as const, id: runId },
  { type: 'Project' as const, id: LIST_TAG_ID },
];

export const tasksApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getTasks: build.query<TaskListOut, TaskListArgs>({
      query: ({ runId, list }) => ({ url: API_PATHS.runTasks(runId), params: { list } }),
      providesTags: (_result, _error, { runId }) => [{ type: 'Tasks', id: runId }],
    }),
    getSections: build.query<SectionsOut, TaskListArgs>({
      query: ({ runId, list }) => ({ url: API_PATHS.runSections(runId), params: { list } }),
    }),
    generateTasks: build.mutation<GenerateTasksOut, { runId: string; body?: GenerateTasksBody }>({
      query: ({ runId, body }) => ({ url: API_PATHS.runTasksGenerate(runId), method: 'POST', body: body ?? {} }),
      invalidatesTags: (_result, _error, { runId }) => [...RUN_LIST_TAGS(runId), { type: 'Tasks', id: runId }],
      // Moves the cached run and status on, so Delivery unlocks at once and polling starts.
      async onQueryStarted({ runId }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(patchRunStatus(runId, data.status));
        } catch {
          // The failed request is already in the mutation's own error state.
        }
      },
    }),
    finalizeTasks: build.mutation<TaskListOut, string>({
      query: (runId) => ({ url: API_PATHS.runTasksFinalize(runId), method: 'POST' }),
      invalidatesTags: (_result, _error, runId) => [...RUN_LIST_TAGS(runId), { type: 'Messages', id: runId }],
      // Caches the saved list and moves the run on, so the page switches to it without a 404 on the old draft.
      async onQueryStarted(runId, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(tasksApi.util.upsertQueryData('getTasks', { runId, list: 'final' }, data));
          dispatch(
            runsApi.util.updateQueryData('getRun', runId, (run) => {
              Object.assign(run, { status: 'tasks_finalized', final_list_no: data.list_no, draft_list_no: null });
            }),
          );
          dispatch(patchRunStatus(runId, 'tasks_finalized'));
        } catch {
          // The failed request is already in the mutation's own error state.
        }
      },
    }),
    // Plan review applies the change to the cache itself, before the request.
    updateTask: build.mutation<TaskOut, { taskId: string; body: UpdateTaskBody }>({
      query: ({ taskId, body }) => ({ url: API_PATHS.task(taskId), method: 'PATCH', body }),
    }),
    deleteTask: build.mutation<DeleteTaskOut, { runId: string; taskId: string }>({
      query: ({ taskId }) => ({ url: API_PATHS.task(taskId), method: 'DELETE' }),
      invalidatesTags: (_result, _error, { runId }) => [{ type: 'Run', id: runId }],
    }),
    updateTaskStatus: build.mutation<TaskOut, { runId: string; taskId: string; status: BoardStatus }>({
      query: ({ taskId, status }) => ({ url: API_PATHS.taskStatus(taskId), method: 'PATCH', body: { status } }),
      invalidatesTags: (_result, error, { runId }) => (error ? [] : RUN_LIST_TAGS(runId)),
      // The card moves at once and goes back if saving fails.
      async onQueryStarted({ runId, taskId, status }, { dispatch, queryFulfilled }) {
        const patch = dispatch(
          tasksApi.util.updateQueryData('getTasks', { runId, list: 'final' }, (list) => {
            const task = list.tasks.find(({ id }) => id === taskId);
            if (task) task.status = status;
          }),
        );
        try {
          await queryFulfilled;
        } catch {
          patch.undo();
        }
      },
    }),
  }),
});

/** Writes a new status into the cached run and status. */
function patchRunStatus(runId: string, status: RunStatus) {
  return (dispatch: (action: unknown) => unknown) => {
    dispatch(
      runsApi.util.updateQueryData('getRun', runId, (run) => {
        run.status = status;
      }),
    );
    dispatch(
      runsApi.util.updateQueryData('getRunStatus', runId, (runStatus) => {
        runStatus.status = status;
      }),
    );
  };
}

export const {
  useGetTasksQuery,
  useGetSectionsQuery,
  useGenerateTasksMutation,
  useFinalizeTasksMutation,
  useUpdateTaskMutation,
  useDeleteTaskMutation,
  useUpdateTaskStatusMutation,
} = tasksApi;
