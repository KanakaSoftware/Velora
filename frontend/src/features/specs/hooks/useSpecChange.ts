import { useState } from 'react';
import { toast } from 'sonner';
import { useSendMessageMutation } from '@/features/runs/api/messagesApi';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import type { ChatEntry } from '@/types/api';

type ChangeKind = 'feedback' | 'answer';

/** A message sent from the panel that the thread hasn't caught up with yet. */
export interface PendingChange {
  kind: ChangeKind;
  text: string;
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

  async function send(kind: ChangeKind, text: string) {
    setPending({ kind, text, failed: false, afterSeq: lastSeq });
    try {
      await sendMessage({ runId, body: { [kind]: text } }).unwrap();
    } catch (error) {
      setPending({ kind, text, failed: true, afterSeq: lastSeq });
      // A 409 says why, e.g. no AI model is set.
      const detail = readConflict(error);
      if (detail) toast.error(detail);
    }
  }

  function retry() {
    if (pending) void send(pending.kind, pending.text);
  }

  return { pending: arrived ? null : pending, sending, send, retry };
}
