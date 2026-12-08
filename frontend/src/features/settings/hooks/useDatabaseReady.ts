import { useGetSetupQuery } from '../api/settingsApi';

/**
 * `false` while the user has no working database, when data routes answer 503; `undefined` while
 * the state loads. If the state can't be read, the app behaves as it did before setup mode existed.
 */
export function useDatabaseReady(): boolean | undefined {
  const { data, isError } = useGetSetupQuery();
  if (isError) return true;
  return data ? data.state === 'ready' : undefined;
}
