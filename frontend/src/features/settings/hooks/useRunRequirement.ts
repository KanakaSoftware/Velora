import { useGetSettingsQuery, useGetSetupQuery } from '../api/settingsApi';
import { runRequirement, type RunRequirement } from '../lib/runRequirements';

/** Whether actions that start a run or a step are blocked, from the cached setup state and settings. */
export function useRunRequirement(): RunRequirement {
  const setup = useGetSetupQuery();
  const settings = useGetSettingsQuery(undefined, { skip: !setup.data });
  return runRequirement({
    setup: setup.data,
    settings: settings.data,
    failed: setup.isError || settings.isError,
  });
}
