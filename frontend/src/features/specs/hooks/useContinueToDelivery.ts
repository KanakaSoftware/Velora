import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useGenerateTasksMutation } from '@/features/delivery/api/tasksApi';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import { routes } from '@/routes/paths';
import type { RunOut, RunStatus } from '@/types/api';
import { SPECS_COPY } from '../constants';

/**
 * Continue to Delivery: with no item list it starts generation and opens Plan review,
 * otherwise it opens Delivery.
 */
export function useContinueToDelivery(run: RunOut, status: RunStatus) {
  const navigate = useNavigate();
  const [generateTasks, { isLoading: starting }] = useGenerateTasksMutation();
  const readConflict = useConflictDetail();
  const hasList = run.draft_list_no !== null || run.final_list_no !== null;
  /** Continue starts generation, so it needs the settings a run needs. */
  const wouldGenerate = !hasList && status !== 'generating_tasks';

  async function continueToDelivery() {
    if (!wouldGenerate) {
      return navigate(routes.runStage(run.project_id, run.run_id, 'delivery'));
    }
    try {
      await generateTasks({ runId: run.run_id }).unwrap();
    } catch (error) {
      toast.error(readConflict(error) ?? SPECS_COPY.generateFailed);
      return;
    }
    navigate(routes.deliveryView(run.project_id, run.run_id, 'plan'));
  }

  return { continueToDelivery, starting, wouldGenerate };
}
