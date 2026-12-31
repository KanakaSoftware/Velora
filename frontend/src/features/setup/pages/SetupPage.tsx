import { ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useTimeout } from 'usehooks-ts';
import { BAD_REQUEST_STATUS, CONFLICT_STATUS, errorDetail, UNPROCESSABLE_STATUS } from '@/api/errorDetail';
import { DatePicker } from '@/components/common/DatePicker';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { Input } from '@/components/ui/input';
import { CONTENT_MAX_WIDTH } from '@/constants/layout';
import { useGetMessagesQuery, useSendMessageMutation } from '@/features/runs/api/messagesApi';
import { useGetRunQuery, useUpdateRunMutation } from '@/features/runs/api/runsApi';
import { useRunOutlet } from '@/features/runs/hooks/useRunOutlet';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import { HoursPerPointField } from '@/features/start/components/HoursPerPointField';
import { NOTE_MAX_LENGTH, type EditSourcesState } from '@/features/start/constants';
import { buildMessageBody } from '@/features/start/lib/buildRequests';
import { hoursPerPointError } from '@/features/start/lib/hoursPerPoint';
import { formatDuration, toIsoDate } from '@/lib/dates';
import { routes } from '@/routes/paths';
import type { RunOut, UpdateRunBody } from '@/types/api';
import type { Attachment } from '@/types/attachments';
import { SentPrompt } from '../components/SentPrompt';
import { SetupFooter } from '../components/SetupFooter';
import { SourcesBlock } from '../components/SourcesBlock';
import { SAVED_LABEL_MS, SETUP_COPY, SETUP_LOCKED_REASONS } from '../constants';
import { firstMessageText } from '../lib/firstMessageText';
import { sentPrompt, sentSources } from '../lib/sentSources';

/** `conflict`: a 409, e.g. no AI model is set. */
type StartProblem = { kind: 'unreadable' | 'conflict'; detail: string } | { kind: 'failed' } | null;

/** The fields of `draft` that differ from the saved run. */
function changedFields(run: RunOut, draft: UpdateRunBody): UpdateRunBody {
  const body: UpdateRunBody = {};
  if (draft.note !== (run.note ?? '')) body.note = draft.note;
  if (draft.start_date !== run.start_date) body.start_date = draft.start_date;
  if (draft.target_end_date !== run.target_end_date) body.target_end_date = draft.target_end_date;
  if (draft.hours_per_point !== undefined && draft.hours_per_point !== run.hours_per_point) {
    body.hours_per_point = draft.hours_per_point;
  }
  return body;
}

function SectionHeading({ children }: { children: string }) {
  return <h2 className="mt-9 text-base font-semibold">{children}</h2>;
}

/** Set up the run: its note, sources, dates and point value, then send the first message. */
export default function SetupPage() {
  const { run } = useRunOutlet();
  const navigate = useNavigate();
  const fromEditSources = useLocation().state as EditSourcesState | null;
  const isCreated = run.status === 'created';

  const [note, setNote] = useState(run.note ?? '');
  // A `created` run has no dates yet: they go with the first message.
  const [startDate, setStartDate] = useState(run.start_date ?? toIsoDate(new Date()));
  const [endDate, setEndDate] = useState(run.target_end_date);
  const [hoursPerPoint, setHoursPerPoint] = useState(String(run.hours_per_point));
  const [description, setDescription] = useState(fromEditSources?.text ?? '');
  const [attachments, setAttachments] = useState<Attachment[]>(fromEditSources?.attachments ?? []);
  const [showSaved, setShowSaved] = useState(false);
  const [problem, setProblem] = useState<StartProblem>(null);

  const [updateRun, { isLoading: saving }] = useUpdateRunMutation();
  const [sendMessage, { isLoading: starting }] = useSendMessageMutation();
  const { refetch: refetchRun } = useGetRunQuery(run.run_id);
  const messages = useGetMessagesQuery(run.run_id, { skip: isCreated });
  useTimeout(() => setShowSaved(false), showSaved ? SAVED_LABEL_MS : null);
  const runBlock = useRunRequirement();
  const readConflict = useConflictDetail();
  // Only a `created` run's Continue sends a message, so only it waits for the run's settings.
  const startBlocked = isCreated && runBlock.blocked;

  // While the run is busy its setup can't change.
  const lockedReason = SETUP_LOCKED_REASONS[run.status] ?? null;
  const hoursError = hoursPerPointError(hoursPerPoint);
  const hours = hoursError ? undefined : Number(hoursPerPoint.trim());
  // Only a started run saves its setup; a `created` run sends it with the first message.
  const changes = changedFields(run, {
    note: note.trim(),
    start_date: startDate,
    target_end_date: endDate ?? undefined,
    hours_per_point: hours,
  });
  const dirty = !isCreated && Object.keys(changes).length > 0;
  const hasSources = description.trim().length > 0 || attachments.length > 0 || note.trim().length > 0;
  const setupProgress = run.steps.find(({ key }) => key === 'setup')?.progress;
  const continueBlockedReason =
    hoursError ??
    (dirty ? SETUP_COPY.saveFirst : isCreated && endDate === null ? SETUP_COPY.pickEndFirst : null) ??
    (startBlocked ? runBlock.reason : null);

  async function save() {
    try {
      await updateRun({ runId: run.run_id, body: changes }).unwrap();
      setShowSaved(true);
    } catch (error) {
      // A 409 means the run got busy after the page loaded: say why and pick up its new status.
      const conflict = errorDetail(error, CONFLICT_STATUS);
      toast.error(conflict ?? SETUP_COPY.saveFailed);
      if (conflict) void refetchRun();
    }
  }

  async function sendFirstMessage(end: string) {
    setProblem(null);
    try {
      const setup = { startDate, endDate: end, note: note.trim() || undefined, hoursPerPoint: hours };
      const body = buildMessageBody(firstMessageText(note, description), attachments, setup);
      await sendMessage({ runId: run.run_id, body }).unwrap();
      // Pick my Brain is locked while the cached run is still `created`. The message is sent, so a failed refetch must not offer Retry.
      await refetchRun().unwrap().catch(() => undefined);
      navigate(routes.runStage(run.project_id, run.run_id, 'questions'));
    } catch (error) {
      // Neither the files nor the repository can be used as they are, so a retry wouldn't help.
      const sourceProblem = errorDetail(error, BAD_REQUEST_STATUS) ?? errorDetail(error, UNPROCESSABLE_STATUS);
      if (sourceProblem) return setProblem({ kind: 'unreadable', detail: sourceProblem });
      const detail = readConflict(error);
      setProblem(detail ? { kind: 'conflict', detail } : { kind: 'failed' });
    }
  }

  function handleContinue() {
    if (!isCreated) return navigate(routes.runStage(run.project_id, run.run_id, 'questions'));
    if (endDate !== null) void sendFirstMessage(endDate);
  }

  return (
    <div className="mx-auto flex w-full flex-col px-9 pt-10 pb-12" style={{ maxWidth: CONTENT_MAX_WIDTH }}>
      <h1 className="text-3xl font-semibold tracking-tight">{SETUP_COPY.title(run.run_number)}</h1>

      <SectionHeading>{SETUP_COPY.aboutHeading}</SectionHeading>
      {/* Before the first message the note is an input; afterwards the sent prompt is shown instead (VEL-023). */}
      {isCreated ? (
        <Input
          className="mt-3 h-10.5"
          value={note}
          maxLength={NOTE_MAX_LENGTH}
          placeholder={SETUP_COPY.notePlaceholder}
          aria-label={SETUP_COPY.noteLabel}
          onChange={(event) => setNote(event.target.value)}
        />
      ) : (
        messages.data && <SentPrompt className="mt-3" prompt={sentPrompt(messages.data.messages)} />
      )}

      <SourcesBlock
        helper={isCreated ? SETUP_COPY.sourcesHelper : (setupProgress ?? '')}
        editable={isCreated}
        description={description}
        attachments={attachments}
        onAdd={(attachment) => setAttachments((current) => [...current, attachment])}
        onRemove={(id) => setAttachments((current) => current.filter((attachment) => attachment.id !== id))}
        onClearDescription={() => setDescription('')}
        sent={sentSources(messages.data?.messages ?? [], SETUP_COPY.sentDescriptionRow)}
      />

      <SectionHeading>{SETUP_COPY.whenHeading}</SectionHeading>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <DatePicker
          label={SETUP_COPY.startDate}
          value={startDate}
          max={endDate ?? undefined}
          disabled={lockedReason !== null}
          onChange={setStartDate}
        />
        <span aria-hidden>–</span>
        <DatePicker
          label={SETUP_COPY.endDate}
          value={endDate}
          placeholder={SETUP_COPY.pickEnd}
          min={startDate}
          disabled={lockedReason !== null}
          onChange={setEndDate}
        />
        {endDate !== null && <span className="text-sm text-muted-foreground">{formatDuration(startDate, endDate)}</span>}
      </div>
      <HoursPerPointField
        className="mt-3"
        value={hoursPerPoint}
        disabled={lockedReason !== null}
        onChange={setHoursPerPoint}
      />

      <Collapsible className="mt-9 border-t pt-4">
        <CollapsibleTrigger asChild>
          <Button type="button" variant="ghost" className="group -ml-2.5 gap-2 text-ink-soft">
            <ChevronRight aria-hidden className="transition-transform group-data-[state=open]:rotate-90" />
            {SETUP_COPY.advanced}
            <span className="font-normal text-muted-foreground">{SETUP_COPY.advancedSummary}</span>
          </Button>
        </CollapsibleTrigger>
        <CollapsibleContent className="mt-3 flex items-center gap-3 pl-5">
          <span className="font-medium">{SETUP_COPY.specTemplate}</span>
          <span className="text-muted-foreground">{SETUP_COPY.specTemplateDefault}</span>
        </CollapsibleContent>
      </Collapsible>

      {problem && (
        <ErrorBanner
          className="mt-6"
          message={problem.kind === 'failed' ? SETUP_COPY.startFailed : problem.detail}
          action={
            problem.kind !== 'unreadable' && (
              <Button type="button" variant="outline" disabled={startBlocked} onClick={handleContinue}>
                {SETUP_COPY.retry}
              </Button>
            )
          }
        />
      )}
      <SetupFooter
        canSave={!isCreated}
        dirty={dirty}
        saveBlockedReason={lockedReason ?? hoursError}
        continueBlockedReason={continueBlockedReason}
        saving={saving}
        showSaved={showSaved}
        starting={starting}
        canContinue={(!isCreated || hasSources) && !startBlocked}
        onSave={() => void save()}
        onContinue={handleContinue}
      />
    </div>
  );
}
