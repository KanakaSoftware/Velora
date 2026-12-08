import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { CONFLICT_STATUS, errorDetail } from '@/api/errorDetail';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { WithReason } from '@/components/common/WithReason';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { SkeletonRows } from '@/components/common/SkeletonRows';
import { CONTENT_MAX_WIDTH } from '@/constants/layout';
import { useGetMessagesQuery } from '@/features/runs/api/messagesApi';
import { runsApi } from '@/features/runs/api/runsApi';
import { ErrorEntryBanner } from '@/features/runs/components/ErrorEntryBanner';
import { useRunOutlet } from '@/features/runs/hooks/useRunOutlet';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import { QUERY_KEYS, routes } from '@/routes/paths';
import type { RunRequirement } from '@/features/settings/lib/runRequirements';
import type { ChatEntry, TaskListKind } from '@/types/api';
import { useFinalizeTasksMutation, useGetSectionsQuery, useGetTasksQuery } from '../api/tasksApi';
import { DeliveryHeader } from '../components/DeliveryHeader';
import { ItemDrawer } from '../components/ItemDrawer';
import { PlanSummaryBar } from '../components/PlanSummaryBar';
import { PlanTree } from '../components/PlanTree';
import { RegenerateDialog } from '../components/RegenerateDialog';
import { DELIVERY_COPY, SKELETON_ROW_COUNT } from '../constants';
import { usePlanEdits } from '../hooks/usePlanEdits';
import { useRegenerate } from '../hooks/useRegenerate';
import { cardChildren, drawerItem } from '../lib/board';
import { failedGeneration, TASKS_FAILED_CODE } from '../lib/generationFailed';
import { buildPlanTree } from '../lib/planTree';
import { planTotal, pointsById } from '../lib/storyPoints';

function TreeSkeleton({ label }: { label?: string }) {
  return (
    <section className="mt-4 rounded-card border bg-card p-3.5 shadow-card" aria-busy>
      {label && <p className="mb-3 text-sm text-muted-foreground">{label}</p>}
      <div className="flex flex-col gap-2.5">
        <SkeletonRows count={SKELETON_ROW_COUNT} rowClassName="h-7 w-full" />
      </div>
    </section>
  );
}

interface GenerationFailureProps {
  entry: ChatEntry;
  runBlock: RunRequirement;
  onRetry: () => void;
}

/** A failed generation with **Retry**; a model error shows its own text and **Open Settings**. */
function GenerationFailure({ entry, runBlock, onRetry }: GenerationFailureProps) {
  const retry = (
    <WithReason reason={runBlock.reason}>
      <Button type="button" variant="outline" disabled={runBlock.blocked} onClick={onRetry}>
        {DELIVERY_COPY.retry}
      </Button>
    </WithReason>
  );
  if (entry.error_code === TASKS_FAILED_CODE) {
    return <ErrorBanner className="mt-3" message={DELIVERY_COPY.generationFailed} action={retry} />;
  }
  return <ErrorEntryBanner className="mt-3" entry={entry} action={retry} />;
}

/** Plan review (`…/delivery/plan`): the proposed breakdown, Regenerate and Create. */
export default function PlanReviewPage() {
  const { run } = useRunOutlet();
  const runId = run.run_id;
  const status = runsApi.endpoints.getRunStatus.useQueryState(runId).data?.status ?? run.status;
  const generating = status === 'generating_tasks';
  const list: TaskListKind | null = run.draft_list_no !== null ? 'draft' : run.final_list_no !== null ? 'final' : null;
  const tasksQuery = useGetTasksQuery({ runId, list: list ?? 'draft' }, { skip: list === null || generating });
  const sections = useGetSectionsQuery({ runId, list: list ?? 'draft' }, { skip: list === null || generating });
  const [params, setParams] = useSearchParams();
  const messages = useGetMessagesQuery(runId).currentData?.messages ?? [];
  const regenerate = useRegenerate(runId);
  const edits = usePlanEdits(runId);
  const [finalizeTasks, { isLoading: creating }] = useFinalizeTasksMutation();
  const [createdCount, setCreatedCount] = useState<number | null>(null);
  const readOnly = list === 'final';
  const tasks = tasksQuery.currentData?.tasks ?? [];
  const failure = generating ? null : failedGeneration(messages, status === 'failed');
  const runBlock = useRunRequirement();
  const roots = buildPlanTree(tasks);
  const openItem = generating ? undefined : drawerItem(tasks, params.get(QUERY_KEYS.item), { epics: true });

  function setOpenItem(itemKey: string | null) {
    setParams((current) => {
      if (itemKey === null) current.delete(QUERY_KEYS.item);
      else current.set(QUERY_KEYS.item, itemKey);
      return current;
    });
  }

  async function create() {
    try {
      const saved = await finalizeTasks(runId).unwrap();
      setCreatedCount(saved.tasks.length);
    } catch (error) {
      toast.error(errorDetail(error, CONFLICT_STATUS) ?? DELIVERY_COPY.createFailed);
    }
  }

  function renderTree() {
    if (generating) return <TreeSkeleton label={DELIVERY_COPY.creatingItems} />;
    if (list === null) return null;
    if (tasksQuery.isError && !tasksQuery.isFetching) {
      return (
        <ErrorBanner
          className="mt-4"
          message={DELIVERY_COPY.loadFailed}
          action={
            <Button type="button" variant="outline" onClick={() => void tasksQuery.refetch()}>
              {DELIVERY_COPY.retry}
            </Button>
          }
        />
      );
    }
    if (!tasksQuery.currentData) return <TreeSkeleton />;
    return (
      <PlanTree
        tasks={tasks}
        readOnly={readOnly}
        retries={edits.retries}
        onMove={(id, place) => void edits.move(id, place)}
        onDelete={(task) => void edits.remove(task)}
        onOpenItem={setOpenItem}
      />
    );
  }

  return (
    <div className="mx-auto w-full px-9 pt-10 pb-12" style={{ maxWidth: CONTENT_MAX_WIDTH }}>
      <DeliveryHeader run={run} view="plan" title={DELIVERY_COPY.planTitle} subtitle={DELIVERY_COPY.planSubtitle} />
      <PlanSummaryBar
        count={generating ? 0 : tasks.length}
        points={generating ? 0 : planTotal(roots)}
        busy={generating || regenerate.starting}
        runBlock={runBlock}
        created={readOnly}
        creating={creating}
        onRegenerate={regenerate.regenerate}
        onCreate={() => void create()}
      />
      {createdCount !== null && (
        <Alert className="mt-3 flex items-center gap-3 rounded-banner border-0 bg-primary-tint">
          <AlertDescription className="flex-1 text-primary-soft-foreground">
            {DELIVERY_COPY.createdBanner(createdCount)}
          </AlertDescription>
          <Link
            to={routes.deliveryView(run.project_id, runId, 'board')}
            className="text-sm font-semibold text-primary-soft-foreground"
          >
            {DELIVERY_COPY.viewBoard}
          </Link>
        </Alert>
      )}
      {readOnly && !generating && <p className="mt-3 text-sm text-muted-foreground">{DELIVERY_COPY.readOnly}</p>}
      {failure && <GenerationFailure entry={failure} runBlock={runBlock} onRetry={regenerate.regenerate} />}
      {renderTree()}
      <RegenerateDialog detail={regenerate.confirmDetail} onConfirm={regenerate.confirm} onCancel={regenerate.cancel} />
      <ItemDrawer
        item={openItem}
        childNodes={openItem ? cardChildren(tasks, openItem.task.id) : []}
        points={pointsById(roots)}
        tasksById={new Map(tasks.map((task) => [task.id, task]))}
        sections={sections.currentData?.sections ?? []}
        projectId={run.project_id}
        runId={runId}
        returnFocusTo="item"
        epicsOpen
        onSaveDetails={readOnly ? undefined : (task, body) => edits.editDetails(task.id, body)}
        retry={openItem && edits.retries[openItem.task.id]}
        onOpenItem={setOpenItem}
        onClose={() => setOpenItem(null)}
      />
    </div>
  );
}
