import { useRef, useState } from 'react';
import { useCreateProjectMutation, useCreateRunMutation } from '@/features/projects/api/projectsApi';
import { useSendMessageMutation } from '@/features/runs/api/messagesApi';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import type { RunMessageResponse } from '@/types/api';
import type { Attachment } from '@/types/attachments';
import { buildMessageBody, runNote } from '../lib/buildRequests';
import { isUnprocessable } from '../lib/unprocessable';

export interface StartInput {
  /** Ignored when the hook is given an existing project. */
  name: string;
  text: string;
  attachments: Attachment[];
  startDate: string;
  endDate: string;
  hoursPerPoint: number;
}

/** Where "Getting it ready" ended. */
export type StartState =
  | { phase: 'idle' }
  | { phase: 'running' }
  | { phase: 'done'; destination: 'questions' | 'specs' }
  /** 422: the backend couldn't read the repository. The run stays `created`. */
  | { phase: 'unreadable'; detail: string }
  /** 409: a setting the run needs is missing or unreadable. */
  | { phase: 'blocked'; detail: string }
  | { phase: 'failed' };

interface Ids {
  projectId: string;
  runId: string;
  /** The number the backend gave the run. */
  runNumber: number;
}

function destinationOf({ status }: RunMessageResponse): 'questions' | 'specs' | null {
  if (status === 'qna_waiting') return 'questions';
  return status === 'generating_spec' || status === 'spec_ready' ? 'specs' : null;
}

/**
 * Creates the project, its run and the first message, in that order; the run's dates, note and point value go with
 * the first message. `start` again after a failure repeats only the calls that haven't succeeded. The
 * chain isn't tied to the page, so leaving it lets the request finish. With `existingProjectId`
 * (New run) the project step is skipped.
 */
export function useStartProject(existingProjectId?: string) {
  const [createProject] = useCreateProjectMutation();
  const [createRun] = useCreateRunMutation();
  const [sendMessage] = useSendMessageMutation();
  const readConflict = useConflictDetail();
  const [state, setState] = useState<StartState>({ phase: 'idle' });
  const [ids, setIds] = useState<Partial<Ids>>({ projectId: existingProjectId });
  const created = useRef<Partial<Ids>>({ projectId: existingProjectId });

  async function ensureRun({ name }: StartInput): Promise<Ids> {
    if (!created.current.projectId) {
      created.current.projectId = (await createProject({ name }).unwrap()).id;
      setIds({ ...created.current });
    }
    if (!created.current.runId) {
      const run = await createRun(created.current.projectId).unwrap();
      created.current.runId = run.run_id;
      created.current.runNumber = run.run_number;
      setIds({ ...created.current });
    }
    return created.current as Ids;
  }

  async function start(input: StartInput) {
    setState({ phase: 'running' });
    try {
      const { runId } = await ensureRun(input);
      const setup = {
        startDate: input.startDate,
        endDate: input.endDate,
        note: runNote(input.text),
        hoursPerPoint: input.hoursPerPoint,
      };
      const body = buildMessageBody(input.text, input.attachments, setup);
      const response = await sendMessage({ runId, body }).unwrap();
      const destination = destinationOf(response);
      setState(destination ? { phase: 'done', destination } : { phase: 'failed' });
    } catch (error) {
      const isMessageStep = Boolean(created.current.runId);
      if (isMessageStep && isUnprocessable(error)) return setState({ phase: 'unreadable', detail: error.data.detail });
      const detail = readConflict(error);
      setState(detail ? { phase: 'blocked', detail } : { phase: 'failed' });
    }
  }

  return { state, ids, start };
}
