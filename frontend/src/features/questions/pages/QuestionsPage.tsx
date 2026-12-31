import { useState } from 'react';
import { CONTENT_MAX_WIDTH } from '@/constants/layout';
import { useGetMessagesQuery, useSendMessageMutation } from '@/features/runs/api/messagesApi';
import { runsApi } from '@/features/runs/api/runsApi';
import { ErrorEntryBanner } from '@/features/runs/components/ErrorEntryBanner';
import { useRunOutlet } from '@/features/runs/hooks/useRunOutlet';
import { notSavedNote, savedTags } from '@/features/runs/lib/answerNotes';
import { latestError } from '@/features/runs/lib/latestError';
import { unreadImagesNote } from '@/features/runs/lib/unreadImages';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import { routes } from '@/routes/paths';
import type { ChatEntry } from '@/types/api';
import { AnsweredHistory, type HistoryItem } from '../components/AnsweredHistory';
import { CompleteCard } from '../components/CompleteCard';
import { QuestionCard } from '../components/QuestionCard';
import { ReadingSkeleton } from '../components/ReadingSkeleton';
import { QUESTIONS_COPY } from '../constants';
import { clearAnswerDraft } from '../hooks/useAnswerDraft';
import { stageOneQna, type AnsweredPair } from '../lib/stageOneQna';

/** An answer sent from this page that the messages haven't caught up with yet. */
interface Submitted {
  question: ChatEntry;
  text: string;
}

/** The tags of what the answer saved, why it saved nothing, and whether it stopped the questions. */
function notesOf({ answer }: AnsweredPair): string[] {
  const notSaved = notSavedNote(answer);
  return [
    ...savedTags(answer),
    ...(notSaved ? [notSaved] : []),
    ...(answer.stopped_questions ? [QUESTIONS_COPY.stoppedQuestions] : []),
  ];
}

/** Pick my Brain (`…/questions`): one question at a time, then the answers so far. */
export default function QuestionsPage() {
  const { run, stages } = useRunOutlet();
  const messages = useGetMessagesQuery(run.run_id);
  const status = runsApi.endpoints.getRunStatus.useQueryState(run.run_id).data;
  const [sendMessage, { isLoading: sending }] = useSendMessageMutation();
  const [submitted, setSubmitted] = useState<Submitted | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const runBlock = useRunRequirement();
  const readConflict = useConflictDetail();

  const { pending, answered } = stageOneQna(
    messages.data?.messages ?? [],
    status?.status ?? run.status,
    status?.stage_no ?? run.current_stage_no,
  );
  const request = messages.data?.messages.find(({ kind }) => kind === 'request');
  const imagesNote = request && unreadImagesNote(request);
  const stage = stages.find((view) => view.stage === 'questions');
  const isReadingAnswer = (status?.status ?? run.status) === 'qna_running' && run.current_stage_no === 1;
  const awaitingMessages = submitted !== null && pending?.seq === submitted.question.seq;
  // The backend saves the answer only once the model has read it.
  const unsaved = submitted && !answered.some(({ question }) => question.seq === submitted.question.seq) ? submitted : null;
  const reading = sending || isReadingAnswer || awaitingMessages;
  const specsPath = routes.runStage(run.project_id, run.run_id, 'specs');

  async function submit(text: string) {
    if (!pending) return;
    const { seq } = pending;
    setSubmitError(null);
    setSubmitted({ question: pending, text });
    try {
      await sendMessage({ runId: run.run_id, body: { answer: text } }).unwrap();
      clearAnswerDraft(run.run_id, seq);
    } catch (error) {
      setSubmitted(null);
      setSubmitError(readConflict(error) ?? QUESTIONS_COPY.submitFailed);
    }
  }

  const history: HistoryItem[] = answered.map((pair) => ({
    key: pair.question.seq,
    question: pair.question.content,
    answer: pair.answer.content,
    notes: notesOf(pair),
  }));
  if (unsaved) {
    history.unshift({ key: unsaved.question.seq, question: unsaved.question.content, answer: unsaved.text, notes: [] });
  }

  function renderCurrent() {
    const failure = stage?.failed ? latestError(messages.data?.messages ?? []) : null;
    if (failure) return <ErrorEntryBanner className="mt-7" entry={failure} />;
    if (reading) return <ReadingSkeleton />;
    if (pending) {
      return (
        <QuestionCard
          key={pending.seq}
          runId={run.run_id}
          question={pending}
          error={submitError}
          runBlock={runBlock}
          onSubmit={(text) => void submit(text)}
        />
      );
    }
    return stage?.state === 'done' ? <CompleteCard specsPath={specsPath} /> : null;
  }

  return (
    <div className="mx-auto w-full px-9 pt-10 pb-12" style={{ maxWidth: CONTENT_MAX_WIDTH }}>
      <h1 className="text-3xl font-semibold tracking-tight">{QUESTIONS_COPY.title}</h1>
      <p className="mt-1 text-muted-foreground">{QUESTIONS_COPY.subtitle}</p>
      {imagesNote && <p className="mt-2 text-sm text-muted-foreground">{imagesNote}</p>}
      {renderCurrent()}
      <AnsweredHistory items={history} />
    </div>
  );
}
