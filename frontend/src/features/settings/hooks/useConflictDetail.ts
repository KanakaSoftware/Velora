import { CONFLICT_STATUS, errorDetail } from '@/api/errorDetail';
import { useAppDispatch } from '@/store/hooks';
import { SETTINGS_TAG, settingsApi } from '../api/settingsApi';

/**
 * Reads a 409's `detail`. A 409 can mean a setting changed after the page loaded, so it also refetches the
 * settings, and the block that explains it shows next.
 */
export function useConflictDetail(): (error: unknown) => string | undefined {
  const dispatch = useAppDispatch();
  return (error) => {
    const detail = errorDetail(error, CONFLICT_STATUS);
    if (detail) dispatch(settingsApi.util.invalidateTags([SETTINGS_TAG]));
    return detail;
  };
}
