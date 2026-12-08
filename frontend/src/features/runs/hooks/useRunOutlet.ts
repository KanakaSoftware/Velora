import { useOutletContext } from 'react-router-dom';
import type { ProjectOut, RunOut } from '@/types/api';
import type { RunStageView } from '../lib/runStages';

/** What `RunLayout` hands to the stage pages. */
export interface RunOutletContext {
  project: ProjectOut;
  run: RunOut;
  stages: RunStageView[];
}

export function useRunOutlet(): RunOutletContext {
  return useOutletContext<RunOutletContext>();
}
