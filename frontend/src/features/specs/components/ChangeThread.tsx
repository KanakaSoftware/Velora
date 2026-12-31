import type { ReactNode } from 'react';
import { BusyLabel } from '@/components/common/BusyLabel';
import { Button } from '@/components/ui/button';
import { savedTags } from '@/features/runs/lib/answerNotes';
import { FINAL_CHECK_COPY } from '@/features/runs/constants';
import { checkActions, isFinalCheck } from '@/features/runs/lib/checkTurn';
import { unreadImagesNote } from '@/features/runs/lib/unreadImages';
import { isModelErrorCode } from '@/features/runs/lib/latestError';
import { OpenSettingsLink } from '@/features/settings/components/OpenSettingsLink';
import type { ChatEntry } from '@/types/api';
import { SPEC_CHANGES_COPY } from '../constants';
import type { PendingChange } from '../hooks/useSpecChange';
import type { ChangeGroup } from '../lib/changeThread';

interface Props {
  groups: ChangeGroup[];
  pending: PendingChange | null;
  /** The typing indicator's text, or `null` when nothing is in progress. */
  busyLabel: string | null;
  /** The run waits for an answer and one can be sent now, so the open check turn or final check gets its buttons. */
  awaitingAnswer: boolean;
  onRetry: () => void;
  onAccept: () => void;
  /** Sends No to the open final check. */
  onDecline: () => void;
}

function UserBubble({ children }: { children: ReactNode }) {
  return (
    <div className="ml-10 max-w-full min-w-0 self-end rounded-card rounded-br-tag bg-selected px-3.5 py-2.5 wrap-anywhere whitespace-pre-wrap">
      {children}
    </div>
  );
}

function AssistantRow({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2.5">
      <span
        className="flex size-6 shrink-0 items-center justify-center rounded-nav bg-foreground text-xs font-bold text-background"
        aria-hidden
      >
        {SPEC_CHANGES_COPY.assistantInitial}
      </span>
      <div className="min-w-0 flex-1 pt-0.5 wrap-anywhere whitespace-pre-wrap">{children}</div>
    </div>
  );
}

/** A change request with the names of its files, which take the text's place when there is none. */
function FeedbackBubble({ text, fileNames, note }: { text: string; fileNames: string[]; note?: string | null }) {
  const files = fileNames.join(', ');
  return (
    <div className="flex flex-col items-end gap-1">
      <UserBubble>{text || files}</UserBubble>
      {text && files && <p className="ml-10 text-xs wrap-anywhere text-muted-foreground">{files}</p>}
      {note && <p className="ml-10 text-xs wrap-anywhere text-muted-foreground">{note}</p>}
    </div>
  );
}

function AnswerBubble({ entry }: { entry: ChatEntry }) {
  const tags = savedTags(entry);
  return (
    <div className="flex flex-col items-end gap-1">
      <UserBubble>{entry.content}</UserBubble>
      {tags.map((tag) => (
        <p key={tag} className="text-xs text-muted-foreground">
          {tag}
        </p>
      ))}
    </div>
  );
}

/** The open question's one-click replies. */
interface OpenActions {
  onAccept: () => void;
  onDecline: () => void;
}

/** The final check's Yes/No buttons, or a check turn's accept button. */
function OpenQuestionButtons({ entry, actions }: { entry: ChatEntry; actions: OpenActions }) {
  if (isFinalCheck(entry)) {
    return (
      <div className="mt-2 flex flex-wrap gap-2">
        <Button type="button" size="sm" onClick={actions.onAccept}>
          {FINAL_CHECK_COPY.regenerate}
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={actions.onDecline}>
          {FINAL_CHECK_COPY.decline}
        </Button>
      </div>
    );
  }
  const checks = checkActions(entry);
  if (!checks) return null;
  return (
    <div className="mt-2">
      <Button type="button" size="sm" onClick={actions.onAccept}>
        {checks.acceptLabel}
      </Button>
    </div>
  );
}

/** A question, with its buttons when it's the open one. */
function QuestionRow({ entry, actions }: { entry: ChatEntry; actions?: OpenActions }) {
  return (
    <AssistantRow>
      {entry.content}
      {actions && <OpenQuestionButtons entry={entry} actions={actions} />}
    </AssistantRow>
  );
}

/** `actions` is set only on the open question, while the panel waits for an answer. */
function Entry({ entry, actions }: { entry: ChatEntry; actions?: OpenActions }) {
  switch (entry.kind) {
    case 'feedback':
      return (
        <FeedbackBubble
          text={entry.content}
          fileNames={entry.attachments?.map(({ name }) => name) ?? []}
          note={unreadImagesNote(entry)}
        />
      );
    case 'answer':
      return <AnswerBubble entry={entry} />;
    case 'question':
      return <QuestionRow entry={entry} actions={actions} />;
    case 'reply':
      return <AssistantRow>{entry.content}</AssistantRow>;
    case 'output':
      return (
        <AssistantRow>
          {entry.content}
          <p className="mt-1 text-xs font-medium text-primary">{SPEC_CHANGES_COPY.specsUpdated}</p>
        </AssistantRow>
      );
    case 'error':
      return (
        <div className="flex flex-col items-start gap-2">
          <p className="text-danger-text">{entry.content}</p>
          {isModelErrorCode(entry.error_code) && <OpenSettingsLink />}
        </div>
      );
    default:
      return null;
  }
}

function Divider({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2.5 text-xs text-muted-foreground">
      <span className="h-px flex-1 bg-border" />
      {label}
      <span className="h-px flex-1 bg-border" />
    </div>
  );
}

/** Feedback rounds, oldest first, then the unsent change and the typing indicator. */
export function ChangeThread({ groups, pending, busyLabel, awaitingAnswer, onRetry, onAccept, onDecline }: Props) {
  if (groups.length === 0 && !pending) {
    return <p className="text-sm text-muted-foreground">{SPEC_CHANGES_COPY.empty}</p>;
  }
  // The open question is the thread's last entry; a sent answer that hasn't arrived yet closes it.
  const openSeq = awaitingAnswer && !pending ? groups.at(-1)?.entries.at(-1)?.seq : undefined;
  return (
    <div className="flex flex-col gap-3.5">
      {groups.map(({ stageNo, label, entries }) => (
        <div key={stageNo} className="flex flex-col gap-3.5">
          <Divider label={label} />
          {entries.map((entry) => (
            <Entry key={entry.seq} entry={entry} actions={entry.seq === openSeq ? { onAccept, onDecline } : undefined} />
          ))}
        </div>
      ))}
      {pending && (
        <div className="flex flex-col items-end gap-1">
          <FeedbackBubble text={pending.text} fileNames={pending.files.map(({ name }) => name)} />
          {pending.failed && (
            <div className="flex items-center gap-2 text-xs text-danger-text">
              {SPEC_CHANGES_COPY.notSent}
              <Button type="button" variant="outline" size="xs" onClick={onRetry}>
                {SPEC_CHANGES_COPY.retry}
              </Button>
            </div>
          )}
        </div>
      )}
      {busyLabel && (
        <AssistantRow>
          <BusyLabel label={busyLabel} />
        </AssistantRow>
      )}
    </div>
  );
}
