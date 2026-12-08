import { createApi } from '@reduxjs/toolkit/query/react';
import { baseQuery } from './baseQuery';

export const TAG_TYPES = ['Project', 'Run', 'Messages', 'Documents', 'Tasks', 'Setup', 'Settings'] as const;

/** Tag id for a whole collection, e.g. `{ type: 'Project', id: LIST_TAG_ID }`. */
export const LIST_TAG_ID = 'LIST';

/** The single RTK Query API. Each feature injects its endpoints. */
export const baseApi = createApi({
  reducerPath: 'api',
  baseQuery,
  tagTypes: TAG_TYPES,
  endpoints: () => ({}),
});
