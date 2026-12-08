import { baseApi } from '@/api/baseApi';
import { API_PATHS } from '@/api/paths';
import type {
  ConfiguredSection,
  ConnectionTestOut,
  DatabaseSavedOut,
  SettingsBody,
  SettingsOut,
  SettingsSectionName,
  SetupOut,
} from '@/types/api';

/** Model and storage save to `PUT /settings/{section}` and answer with the saved section. */
export type SavableSection = Exclude<SettingsSectionName, 'database'>;

export const SETUP_TAG = 'Setup' as const;
export const SETTINGS_TAG = 'Settings' as const;

/** Setup state and Settings. */
export const settingsApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getSetup: build.query<SetupOut, void>({
      query: () => API_PATHS.setup(),
      providesTags: [SETUP_TAG],
    }),
    getSettings: build.query<SettingsOut, void>({
      query: () => API_PATHS.settings(),
      providesTags: [SETTINGS_TAG],
    }),
    testSection: build.mutation<ConnectionTestOut, { section: SettingsSectionName; body: SettingsBody }>({
      query: ({ section, body }) => ({ url: API_PATHS.settingsTest(section), method: 'POST', body }),
    }),
    // Refetching the settings lifts the blocks that depend on them.
    saveSection: build.mutation<ConfiguredSection, { section: SavableSection; body: SettingsBody }>({
      query: ({ section, body }) => ({ url: API_PATHS.settingsSection(section), method: 'PUT', body }),
      invalidatesTags: (result) => (result ? [SETTINGS_TAG] : []),
    }),
    // Everything the user sees comes from their database, so a new one reloads it all.
    saveDatabase: build.mutation<DatabaseSavedOut, SettingsBody>({
      query: (body) => ({ url: API_PATHS.settingsSection('database'), method: 'PUT', body }),
      async onQueryStarted(_body, { dispatch, queryFulfilled }) {
        try {
          await queryFulfilled;
        } catch {
          return; // The form shows the error; the old database stays in use.
        }
        dispatch(baseApi.util.resetApiState());
      },
    }),
  }),
});

export const {
  useGetSetupQuery,
  useGetSettingsQuery,
  useTestSectionMutation,
  useSaveSectionMutation,
  useSaveDatabaseMutation,
} = settingsApi;
