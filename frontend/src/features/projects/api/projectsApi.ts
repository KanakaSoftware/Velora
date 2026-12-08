import { baseApi, LIST_TAG_ID } from '@/api/baseApi';
import { API_PATHS } from '@/api/paths';
import type {
  CreateProjectBody,
  ProjectListOut,
  ProjectOut,
  RunListOut,
  RunOut,
  UpdateProjectBody,
} from '@/types/api';

const PROJECT_LIST_TAG = { type: 'Project', id: LIST_TAG_ID } as const;
const RUN_LIST_TAG = { type: 'Run', id: LIST_TAG_ID } as const;

export const projectsApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getProjects: build.query<ProjectListOut, void>({
      query: () => API_PATHS.projects(),
      providesTags: [PROJECT_LIST_TAG],
    }),
    getProject: build.query<ProjectOut, string>({
      query: (projectId) => API_PATHS.project(projectId),
      // The list tag too, so a run's status change (which invalidates it) refreshes the open project's chip.
      providesTags: (_result, _error, projectId) => [{ type: 'Project', id: projectId }, PROJECT_LIST_TAG],
    }),
    createProject: build.mutation<ProjectOut, CreateProjectBody>({
      query: (body) => ({ url: API_PATHS.projects(), method: 'POST', body }),
      invalidatesTags: [PROJECT_LIST_TAG],
    }),
    updateProject: build.mutation<ProjectOut, { projectId: string; body: UpdateProjectBody }>({
      query: ({ projectId, body }) => ({ url: API_PATHS.project(projectId), method: 'PATCH', body }),
      invalidatesTags: (_result, _error, { projectId }) => [{ type: 'Project', id: projectId }, PROJECT_LIST_TAG],
    }),
    deleteProject: build.mutation<void, string>({
      query: (projectId) => ({ url: API_PATHS.project(projectId), method: 'DELETE' }),
      invalidatesTags: [PROJECT_LIST_TAG],
    }),
    getProjectRuns: build.query<RunListOut, string>({
      query: (projectId) => API_PATHS.projectRuns(projectId),
      providesTags: (result) => [RUN_LIST_TAG, ...(result?.runs ?? []).map((run) => ({ type: 'Run' as const, id: run.run_id }))],
    }),
    // The backend creates an empty run; its dates and note come with the first message.
    createRun: build.mutation<RunOut, string>({
      query: (projectId) => ({ url: API_PATHS.projectRuns(projectId), method: 'POST' }),
      invalidatesTags: (_result, _error, projectId) => [
        { type: 'Project', id: projectId },
        PROJECT_LIST_TAG,
        RUN_LIST_TAG,
      ],
    }),
  }),
});

export const {
  useGetProjectsQuery,
  useGetProjectQuery,
  useCreateProjectMutation,
  useUpdateProjectMutation,
  useDeleteProjectMutation,
  useGetProjectRunsQuery,
  useCreateRunMutation,
} = projectsApi;
