import { Lightbulb } from 'lucide-react';
import { useRef } from 'react';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { COMPOSER_TEXT_MAX_HEIGHT } from '@/constants/composer';
import { ACCEPT_REPLY, FINAL_CHECK_COPY } from '@/features/runs/constants';
import { checkActions, isFinalCheck, type CheckActions } from '@/features/runs/lib/checkTurn';
import type { RunRequirement } from '@/features/settings/lib/runRequirements';
import type { ChatEntry } from '@/types/api';
import { QUESTIONS_COPY } from '../constants';
import { useAnswerDraft } from '../hooks/useAnswerDraft';
import { questionParts } from '../lib/questionParts';

/** The first-round final check: Yes generates; a No only re-asks, so its button opens the answer box for a change. */
const FINAL_CHECK_ACTIONS: CheckActions = {
  acceptLabel: FINAL_CHECK_COPY.generate,
  changeLabel: FINAL_CHECK_COPY.change,
};

interface Props {
  runId: string;
  question: ChatEntry;
  /** Shown above the card's form after a failed submit. */
  error: string | null;
  /** Submit waits for the settings a run needs, with the reason as its tooltip. */
  runBlock: RunRequirement;
  onSubmit: (answer: string) => void;
}

/** The open question and its answer box. Keyed by the question, so each one has its own draft. */
export function QuestionCard({ runId, question, error, runBlock, onSubmit }: Props) {
  const [draft, setDraft] = useAnswerDraft(runId, question.seq);
  const { lead, question: text } = questionParts(question.content);
  const canSubmit = draft.trim().length > 0 && !runBlock.blocked;
  const answerRef = useRef<HTMLTextAreaElement>(null);
  // Pick my Brain is the first round, so the final check here generates rather than regenerates.
  const actions = isFinalCheck(question) ? FINAL_CHECK_ACTIONS : checkActions(question);

  /** Fills the answer box and puts the cursor at the end, after the new value renders. */
  function applySuggestion(suggestion: string) {
    setDraft(suggestion);
    requestAnimationFrame(() => {
      answerRef.current?.focus();
      answerRef.current?.setSelectionRange(suggestion.length, suggestion.length);
    });
  }

  return (
    <div className="mt-7 rounded-card border bg-card p-6 shadow-card">
      <p className="flex items-center gap-2 text-sm font-medium text-warn-text">
        <span className="size-1.75 rounded-full bg-warn" aria-hidden />
        {QUESTIONS_COPY.waiting}
      </p>
      {lead.map((paragraph, index) => (
        <p key={`${index}:${paragraph}`} className="mt-2.5 text-sm whitespace-pre-line text-muted-foreground">
          {paragraph}
        </p>
      ))}
      <p className="mt-2.5 text-lg leading-snug font-medium text-pretty">{text}</p>
      {actions && (
        <div className="mt-3.5 flex flex-wrap gap-2">
          <WithReason reason={runBlock.reason}>
            <Button type="button" disabled={runBlock.blocked} onClick={() => onSubmit(ACCEPT_REPLY)}>
              {actions.acceptLabel}
            </Button>
          </WithReason>
          <Button type="button" variant="outline" onClick={() => answerRef.current?.focus()}>
            {actions.changeLabel}
          </Button>
        </div>
      )}
      {/* On a check turn or the final check `recommendation` is the value being checked, not a suggestion. */}
      {!actions && question.recommendation && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-3.5 h-auto max-w-full justify-start rounded-full px-3.5 py-1.5 text-left whitespace-normal"
          onClick={() => applySuggestion(question.recommendation ?? '')}
        >
          <Lightbulb className="shrink-0 fill-warn text-warn" aria-hidden />
          <span>
            <span className="font-medium">{QUESTIONS_COPY.suggested}:</span> {question.recommendation}
          </span>

        </Button>
      )}
      <Textarea
        ref={answerRef}
        autoFocus
        style={{ maxHeight: COMPOSER_TEXT_MAX_HEIGHT }}
        className="mt-4.5 min-h-27.5"
        value={draft}
        placeholder={QUESTIONS_COPY.answerPlaceholder}
        aria-label={text}
        onChange={(event) => setDraft(event.target.value)}
      />
      {error && (
        <ErrorBanner
          className="mt-3.5"
          message={error}
          action={
            <WithReason reason={runBlock.reason}>
              <Button type="button" variant="outline" disabled={!canSubmit} onClick={() => onSubmit(draft.trim())}>
                {QUESTIONS_COPY.retry}
              </Button>
            </WithReason>
          }
        />
      )}
      <div className="mt-3.5 flex justify-end">
        <WithReason reason={runBlock.reason}>
          <Button type="button" size="lg" disabled={!canSubmit} onClick={() => onSubmit(draft.trim())}>
            {QUESTIONS_COPY.submit}
          </Button>
        </WithReason>
      </div>
    </div>
  );
}
