import { useEffect, useRef } from 'react';
import { CloseIconButton } from '@/components/common/CloseIconButton';
import { CHAT_PANEL_MIN_WIDTH, CHAT_PANEL_WIDTH, SHELL_HEADER_HEIGHT } from '@/constants/layout';
import { useGetMessagesQuery } from '@/features/runs/api/messagesApi';
import { ACCEPT_REPLY, DECLINE_REPLY } from '@/features/runs/constants';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import type { RunStatus } from '@/types/api';
import { SPEC_CHANGES_COPY } from '../constants';
import { useSpecChange } from '../hooks/useSpecChange';
import { changeThread } from '../lib/changeThread';
import { composerMode, type ComposerKind } from '../lib/composerMode';
import { ChangeComposer } from './ChangeComposer';
import { ChangeThread } from './ChangeThread';

interface Props {
  runId: string;
  status: RunStatus;
  onClose: () => void;
}

/** The thread's typing indicator: thinking until the specs are being rewritten, `null` when idle. */
function busyLabelFor(sending: boolean, kind: ComposerKind): string | null {
  if (kind === 'updating') return SPEC_CHANGES_COPY.updating;
  if (sending || kind === 'thinking') return SPEC_CHANGES_COPY.thinking;
  return null;
}

/** Spec changes: the feedback-round thread and its composer, as a full-height third column. */
export function SpecChangesPanel({ runId, status, onClose }: Props) {
  const messagesQuery = useGetMessagesQuery(runId);
  const messages = messagesQuery.data?.messages ?? [];
  const { pending, sending, send, retry } = useSpecChange(runId, messages);
  const runBlock = useRunRequirement();
  const threadRef = useRef<HTMLDivElement>(null);
  const mode = composerMode(status);
  const busyLabel = busyLabelFor(sending, mode.kind);
  const groups = changeThread(messages);

  useEffect(() => {
    const thread = threadRef.current;
    if (thread) thread.scrollTop = thread.scrollHeight;
  }, [messages.length, pending, busyLabel]);

  return (
    <aside
      className="flex h-svh flex-col border-l bg-card"
      style={{ flex: `0 1 ${CHAT_PANEL_WIDTH}`, minWidth: CHAT_PANEL_MIN_WIDTH }}
      aria-label={SPEC_CHANGES_COPY.title}
    >
      <div className="flex shrink-0 items-center gap-2.5 border-b pr-3 pl-4.5" style={{ height: SHELL_HEADER_HEIGHT }}>
        <h2 className="flex-1 font-semibold">{SPEC_CHANGES_COPY.title}</h2>
        <CloseIconButton onClick={onClose} />
      </div>
      <div ref={threadRef} className="flex-1 overflow-auto px-4.5 pt-4.5 pb-3">
        <ChangeThread
          groups={groups}
          // An answer is saved only once the model has read it, so a failed run may never have saved it.
          pending={pending && { ...pending, failed: pending.failed || mode.kind === 'failed' }}
          busyLabel={busyLabel}
          awaitingAnswer={mode.kind === 'answer' && !sending && !runBlock.blocked}
          onRetry={() => void retry()}
          onAccept={() => void send('answer', ACCEPT_REPLY)}
          onDecline={() => void send('answer', DECLINE_REPLY)}
        />
      </div>
      <div className="shrink-0 border-t px-4 pt-3 pb-4">
        <ChangeComposer
          placeholder={mode.placeholder}
          disabled={sending || (mode.kind !== 'feedback' && mode.kind !== 'answer')}
          // Until the thread loads, a sent change couldn't be told apart from the entries already in it.
          canSend={messagesQuery.data !== undefined && !runBlock.blocked}
          blockedReason={runBlock.reason}
          canAttach={mode.kind === 'feedback'}
          onSend={(text, files) => send(mode.kind === 'answer' ? 'answer' : 'feedback', text, files)}
        />
      </div>
    </aside>
  );
}
