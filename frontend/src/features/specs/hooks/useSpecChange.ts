import { useState } from 'react';
import { toast } from 'sonner';
import { BAD_REQUEST_STATUS, errorDetail } from '@/api/errorDetail';
import { useSendMessageMutation } from '@/features/runs/api/messagesApi';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import type { ChatEntry } from '@/types/api';

type ChangeKind = 'feedback' | 'answer';

/** A message sent from the panel that the thread hasn't caught up with yet. */
export interface PendingChange {
  kind: ChangeKind;
  text: string;
  files: File[];
  failed: boolean;
  /** The thread's last `seq` when it was sent. */
  afterSeq: number;
}

const USER_KINDS: readonly ChatEntry['kind'][] = ['feedback', 'answer'];

/**
 * Sends feedback or an answer from the Spec changes panel. The bubble shows at once,
 * stays until the refetched thread holds it, and is marked "Not sent" when the send fails.
 */
export function useSpecChange(runId: string, messages: ChatEntry[]) {
  const [sendMessage, { isLoading: sending }] = useSendMessageMutation();
  const [pending, setPending] = useState<PendingChange | null>(null);
  const readConflict = useConflictDetail();
  const lastSeq = messages.at(-1)?.seq ?? 0;
  const arrived = messages.some(({ seq, kind }) => pending !== null && seq > pending.afterSeq && USER_KINDS.includes(kind));

  /** Why the backend refused the files, else `null`. Refused files need another choice, so no bubble is kept. */
  async function send(kind: ChangeKind, text: string, files: File[] = []): Promise<string | null> {
    const change = { kind, text, files, afterSeq: lastSeq };
    setPending({ ...change, failed: false });
    try {
      await sendMessage({ runId, body: { [kind]: text, files } }).unwrap();
      return null;
    } catch (error) {
      const refusal = errorDetail(error, BAD_REQUEST_STATUS);
      setPending(refusal ? null : { ...change, failed: true });
      if (refusal) return refusal;
      // A 409 says why, e.g. no AI model is set.
      const detail = readConflict(error);
      if (detail) toast.error(detail);
      return null;
    }
  }

  async function retry() {
    if (!pending) return;
    const refusal = await send(pending.kind, pending.text, pending.files);
    if (!refusal) return;
    // The composer is empty by now, so the bubble keeps the text.
    setPending({ ...pending, failed: true });
    toast.error(refusal);
  }

  return { pending: arrived ? null : pending, sending, send, retry };
}
