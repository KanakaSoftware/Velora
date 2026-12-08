import type { DeliveryView } from '@/routes/paths';
import type { RunOut } from '@/types/api';

/** Where `…/delivery` redirects. */
export function deliveryView(run: RunOut): DeliveryView {
  const showsPlan = run.draft_list_no !== null || run.status === 'generating_tasks' || run.final_list_no === null;
  return showsPlan ? 'plan' : 'board';
}
