import { useState } from 'react';
import { DndContext, DragOverlay, PointerSensor, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { Navigate, useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { BOARD_MAX_WIDTH } from '@/constants/layout';
import { cn } from '@/lib/utils';
import { useRunOutlet } from '@/features/runs/hooks/useRunOutlet';
import { QUERY_KEYS, routes } from '@/routes/paths';
import { BOARD_STATUSES, type BoardStatus, type TaskOut } from '@/types/api';
import { useGetSectionsQuery, useGetTasksQuery, useUpdateTaskStatusMutation } from '../api/tasksApi';
import { BoardCardOverlay } from '../components/BoardCardView';
import { BoardColumn } from '../components/BoardColumn';
import { BoardFilters } from '../components/BoardFilters';
import { DeliveryHeader } from '../components/DeliveryHeader';
import { ItemDrawer } from '../components/ItemDrawer';
import { BOARD_COLUMN_MIN_HEIGHT, CHANGED_FILTER_ON, DELIVERY_COPY, DRAG_ACTIVATION_DISTANCE_PX } from '../constants';
import { boardCards, cardChildren, cardsByStatus, drawerItem, dropStatus, filterCards } from '../lib/board';
import { buildPlanTree } from '../lib/planTree';
import { pointsById, roundPoints } from '../lib/storyPoints';

const COLUMNS_GRID = 'grid grid-cols-[repeat(5,minmax(180px,1fr))] items-start gap-3 overflow-x-auto pb-1.5';

function BoardSkeleton() {
  return (
    <div className={cn(COLUMNS_GRID, 'mt-4.5')} aria-busy>
      {BOARD_STATUSES.map((status) => (
        <Skeleton key={status} className="rounded-card" style={{ minHeight: BOARD_COLUMN_MIN_HEIGHT }} />
      ))}
    </div>
  );
}

/** The Board (`…/delivery/board?epic=&item=&changed=`): the final list's cards by status. */
export default function BoardPage() {
  const { run } = useRunOutlet();
  const runId = run.run_id;
  const [params, setParams] = useSearchParams();
  const tasksQuery = useGetTasksQuery({ runId, list: 'final' }, { skip: run.final_list_no === null });
  const sections = useGetSectionsQuery({ runId, list: 'final' }, { skip: run.final_list_no === null });
  const [updateTaskStatus] = useUpdateTaskStatusMutation();
  const [activeId, setActiveId] = useState<string | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: DRAG_ACTIVATION_DISTANCE_PX } }),
  );

  if (run.final_list_no === null) return <Navigate to={routes.deliveryView(run.project_id, runId, 'plan')} replace />;

  const list = tasksQuery.currentData;
  const tasks = list?.tasks ?? [];
  const roots = buildPlanTree(tasks);
  const points = pointsById(roots);
  const epics = roots.map(({ task }) => task);
  const allCards = boardCards(tasks);
  const tasksById = new Map(tasks.map((task) => [task.id, task]));
  const epicParam = params.get(QUERY_KEYS.epic);
  const epicKey = epics.some(({ item_key }) => item_key === epicParam) ? epicParam : null;
  const specsChanged = list?.specs_changed_since_tasks ?? false;
  const changedOnly = specsChanged && params.get(QUERY_KEYS.changed) === CHANGED_FILTER_ON;
  const cards = filterCards(allCards, { epicKey, changedOnly });
  const columns = cardsByStatus(cards);
  const openItem = drawerItem(tasks, params.get(QUERY_KEYS.item));
  const total = roundPoints(allCards.reduce((sum, card) => sum + card.points, 0));
  const activeCard = cards.find(({ task }) => task.id === activeId);

  function setParam(key: string, value: string | null) {
    setParams((current) => {
      if (value === null) current.delete(key);
      else current.set(key, value);
      return current;
    });
  }

  function changeStatus(task: TaskOut, status: BoardStatus) {
    updateTaskStatus({ runId, taskId: task.id, status })
      .unwrap()
      .catch(() => toast.error(DELIVERY_COPY.statusFailed));
  }

  function handleDragEnd({ active, over }: DragEndEvent) {
    setActiveId(null);
    const task = tasksById.get(String(active.id));
    const status = task && dropStatus(task, over ? String(over.id) : null);
    if (task && status) changeStatus(task, status);
  }

  function renderColumns() {
    if (tasksQuery.isError && !tasksQuery.isFetching) {
      return (
        <ErrorBanner
          className="mt-4.5"
          message={DELIVERY_COPY.loadFailed}
          action={
            <Button type="button" variant="outline" onClick={() => void tasksQuery.refetch()}>
              {DELIVERY_COPY.retry}
            </Button>
          }
        />
      );
    }
    if (!list) return <BoardSkeleton />;
    return (
      <>
        {cards.length === 0 && (epicKey !== null || changedOnly) && (
          <p className="mt-4 text-sm text-muted-foreground">
            {changedOnly ? DELIVERY_COPY.noChangedItems : DELIVERY_COPY.noEpicItems}
          </p>
        )}
        <DndContext
          sensors={sensors}
          onDragStart={({ active }) => setActiveId(String(active.id))}
          onDragEnd={handleDragEnd}
          onDragCancel={() => setActiveId(null)}
        >
          <div className={cn(COLUMNS_GRID, 'mt-4.5')}>
            {BOARD_STATUSES.map((status) => (
              <BoardColumn
                key={status}
                status={status}
                cards={columns[status]}
                onOpen={(itemKey) => setParam(QUERY_KEYS.item, itemKey)}
              />
            ))}
          </div>
          <DragOverlay>{activeCard && <BoardCardOverlay card={activeCard} />}</DragOverlay>
        </DndContext>
      </>
    );
  }

  return (
    <div className="mx-auto w-full px-9 pt-10 pb-12" style={{ maxWidth: BOARD_MAX_WIDTH }}>
      <DeliveryHeader
        run={run}
        view="board"
        title={DELIVERY_COPY.boardTitle}
        subtitle={list ? DELIVERY_COPY.boardSubtitle(allCards.length, epics.length, total) : ''}
      />
      {list && (
        <BoardFilters
          epics={epics}
          epicKey={epicKey}
          specsChanged={specsChanged}
          changedOnly={changedOnly}
          onEpicChange={(key) => setParam(QUERY_KEYS.epic, key)}
          onChangedOnlyChange={(on) => setParam(QUERY_KEYS.changed, on ? CHANGED_FILTER_ON : null)}
        />
      )}
      {renderColumns()}
      <ItemDrawer
        item={openItem}
        childNodes={openItem ? cardChildren(tasks, openItem.task.id) : []}
        points={points}
        tasksById={tasksById}
        sections={sections.currentData?.sections ?? []}
        projectId={run.project_id}
        runId={runId}
        returnFocusTo="card"
        onStatusChange={changeStatus}
        onOpenItem={(itemKey) => setParam(QUERY_KEYS.item, itemKey)}
        onClose={() => setParam(QUERY_KEYS.item, null)}
      />
    </div>
  );
}
