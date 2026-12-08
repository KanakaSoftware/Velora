import { baseApi, LIST_TAG_ID } from '@/api/baseApi';
import { API_PATHS } from '@/api/paths';
import type { DocumentsOut } from '@/types/api';

/** The tag of the run's document list (`LIST_TAG_ID`) or of one doc's Markdown, beside the run-wide `runId` tag. */
function documentTag(runId: string, id: string) {
  return { type: 'Documents' as const, id: `${runId}:${id}` };
}

/** Tags of the run's document list and of the given docs' Markdown, to refetch only what changed. */
export function documentTags(runId: string, docs: string[]) {
  return [LIST_TAG_ID, ...docs].map((id) => documentTag(runId, id));
}

/** The Markdown as text; an error body as JSON, so a 409's or 404's `detail` can be read. */
async function documentResponse(response: Response): Promise<unknown> {
  const text = await response.text();
  if (response.ok) return text;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export interface DocumentArgs {
  runId: string;
  /** Registry name, e.g. `hld`. */
  doc: string;
  /** Defaults to the latest version. */
  version?: number;
}

export const documentsApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getDocuments: build.query<DocumentsOut, string>({
      query: (runId) => API_PATHS.runDocuments(runId),
      providesTags: (_result, _error, runId) => [{ type: 'Documents', id: runId }, documentTag(runId, LIST_TAG_ID)],
    }),
    /** The document's Markdown. */
    getDocument: build.query<string, DocumentArgs>({
      query: ({ runId, doc, version }) => ({
        url: API_PATHS.runDocument(runId, doc),
        params: version === undefined ? undefined : { version },
        responseHandler: documentResponse,
      }),
      providesTags: (_result, _error, { runId, doc }) => [{ type: 'Documents', id: runId }, documentTag(runId, doc)],
    }),
  }),
});

export const { useGetDocumentsQuery, useGetDocumentQuery } = documentsApi;
