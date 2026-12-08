import { useEffect } from 'react';
import { onApiEvent } from '@/api/apiEvents';
import { useAppDispatch } from '@/store/hooks';
import type { SetupOut } from '@/types/api';
import { SETUP_TAG, settingsApi, useGetSetupQuery } from '../api/settingsApi';

/** The caller's setup state, for the app shell. A 503 re-reads it. */
export function useSetupState(): SetupOut | undefined {
  const dispatch = useAppDispatch();
  const { data } = useGetSetupQuery();

  useEffect(
    () =>
      onApiEvent((event) => {
        if (event === 'database_not_configured') dispatch(settingsApi.util.invalidateTags([SETUP_TAG]));
      }),
    [dispatch],
  );

  return data;
}
