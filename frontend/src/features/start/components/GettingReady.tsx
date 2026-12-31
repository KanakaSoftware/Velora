import { useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useUpdateProjectMutation } from '@/features/projects/api/projectsApi';
import { routes } from '@/routes/paths';
import type { Attachment } from '@/types/attachments';
import { START_COPY, type EditSourcesState } from '../constants';
import { useStartProject, type StartInput, type StartState } from '../hooks/useStartProject';
import { buildProgressSteps } from '../lib/buildProgressSteps';
import { ProgressSteps, type ProgressPhase } from './ProgressSteps';
import { ProjectNameField } from './ProjectNameField';
import { PromptPreview } from './PromptPreview';
import { StartForm, type StartDetails } from './StartForm';
import { StartResult } from './StartResult';
import { Timeline } from './Timeline';

const BACKGROUND_FAILURES = {
  rename: 'Could not rename the project.',
} as const;

const PHASE_BY_STATE: Record<StartState['phase'], ProgressPhase> = {
  idle: 'pending',
  running: 'running',
  done: 'done',
  unreadable: 'error',
  filesRefused: 'error',
  blocked: 'error',
  failed: 'error',
  runFailed: 'error',
};

interface Props {
  text: string;
  attachments: Attachment[];
  /** Returns to the composer from the form. */
  onBack: () => void;
  /** New run: the project exists, so the form has a fixed title instead of the name field. */
  existingRun?: { project: { id: string; name: string }; runNumberPreview: number };
}

/** The second step of `/app` and of New run: the start form, then the first message's progress. */
export function GettingReady({ text, attachments, onBack, existingRun }: Props) {
  const navigate = useNavigate();
  const { state, ids, start } = useStartProject(existingRun?.project.id);
  const [updateProject] = useUpdateProjectMutation();
  const [details, setDetails] = useState<StartDetails | null>(null);
  const runTitle = existingRun && START_COPY.runTitle(existingRun.project.name, ids.runNumber ?? existingRun.runNumberPreview);

  const hasText = text.trim().length > 0;
  const repoStepIndex = attachments.findIndex(({ kind }) => kind === 'repo') + 1;
  const detailOnStep = state.phase === 'unreadable' && repoStepIndex > 0;

  function inputOf({ name, timeline }: StartDetails): StartInput {
    return {
      name,
      text,
      attachments,
      startDate: timeline.start,
      endDate: timeline.end,
      hoursPerPoint: Number(timeline.hoursPerPoint.trim()),
    };
  }

  if (!details) {
    return (
      <Shell>
        <StartForm
          fixedTitle={runTitle}
          text={text}
          onBack={onBack}
          onStart={(next) => {
            setDetails(next);
            void start(inputOf(next));
          }}
        />
      </Shell>
    );
  }

  function renameProject(next: string) {
    if (!details || !ids.projectId) return;
    const previous = details.name;
    setDetails({ ...details, name: next });
    updateProject({ projectId: ids.projectId, body: { name: next } })
      .unwrap()
      .catch(() => {
        setDetails((current) => current && { ...current, name: previous });
        toast.error(BACKGROUND_FAILURES.rename);
      });
  }

  function editSources() {
    if (!ids.projectId || !ids.runId) return;
    const sources: EditSourcesState = { text, attachments };
    navigate(routes.runStage(ids.projectId, ids.runId, 'setup'), { state: sources });
  }

  const questionsPath = ids.projectId && ids.runId ? routes.runStage(ids.projectId, ids.runId, 'questions') : null;
  const specsPath = ids.projectId && ids.runId ? routes.runStage(ids.projectId, ids.runId, 'specs') : null;

  return (
    <Shell>
      {runTitle ? (
        <h1 className="mt-3.5 truncate text-3xl font-semibold tracking-tight" title={runTitle}>
          {runTitle}
        </h1>
      ) : (
        <>
          <div className="mt-3.5 -ml-2">
            <ProjectNameField name={details.name} canRename={Boolean(ids.projectId)} onRename={renameProject} />
          </div>
          <p className="text-sm text-muted-foreground">{START_COPY.nameRenamable}</p>
        </>
      )}
      <PromptPreview text={text} />
      <h2 className="mt-5.5 text-xs font-medium text-muted-foreground">{START_COPY.gettingReady}</h2>
      <ProgressSteps
        steps={buildProgressSteps(hasText, attachments)}
        phase={PHASE_BY_STATE[state.phase]}
        problem={detailOnStep && state.phase === 'unreadable' ? { stepIndex: repoStepIndex, text: state.detail } : undefined}
      />
      <StartResult
        state={state}
        questionsPath={questionsPath}
        specsPath={specsPath}
        detailOnStep={detailOnStep}
        onRetry={() => void start(inputOf(details))}
        onEditSources={editSources}
      />
      <div className="mt-3.5 flex flex-wrap items-center gap-x-1.5 text-sm text-muted-foreground">
        {/* The dates and point value went with the first message, so they can't change here. */}
        <Timeline range={details.timeline} readOnly />
        <span className="flex-1" />
        <span>{START_COPY.leaveHint}</span>
      </div>
    </Shell>
  );
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-1 justify-center px-6 pt-[10vh] pb-16">
      <div className="w-full max-w-155">{children}</div>
    </div>
  );
}
