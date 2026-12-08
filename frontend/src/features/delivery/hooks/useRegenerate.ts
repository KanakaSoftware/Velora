import { useState } from 'react';
import { toast } from 'sonner';
import { CONFLICT_STATUS, errorCode } from '@/api/errorDetail';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import { useGenerateTasksMutation } from '../api/tasksApi';
import { DELIVERY_COPY } from '../constants';

const CONFIRM_REQUIRED = 'confirm_required';

/**
 * Regenerate and Retry. A `confirm_required` 409 asks first, with the backend's `detail`;
 * confirming repeats the call with `confirm: true`.
 */
export function useRegenerate(runId: string) {
  const [generateTasks, { isLoading }] = useGenerateTasksMutation();
  const [confirmDetail, setConfirmDetail] = useState<string | null>(null);
  const readConflict = useConflictDetail();

  async function request(confirm: boolean) {
    setConfirmDetail(null);
    try {
      await generateTasks({ runId, body: { confirm } }).unwrap();
    } catch (error) {
      const detail = readConflict(error);
      if (detail && errorCode(error, CONFLICT_STATUS) === CONFIRM_REQUIRED) return setConfirmDetail(detail);
      toast.error(detail ?? DELIVERY_COPY.regenerateFailed);
    }
  }

  return {
    regenerate: () => void request(false),
    confirm: () => void request(true),
    cancel: () => setConfirmDetail(null),
    confirmDetail,
    starting: isLoading,
  };
}
