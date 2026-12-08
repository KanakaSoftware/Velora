import { useState } from 'react';
import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core';
import { SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from '@dnd-kit/sortable';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import type { TaskOut } from '@/types/api';
import { DELIVERY_COPY, DRAG_ACTIVATION_DISTANCE_PX } from '../constants';
import { dropTarget, type PlanPlace } from '../lib/planMoves';
import { allNodes, buildPlanTree, descendantCount, visibleRows, type PlanNode } from '../lib/planTree';
import { pointsById } from '../lib/storyPoints';
import { PlanRow, type DropState } from './PlanRow';

interface Props {
  tasks: TaskOut[];
  readOnly: boolean;
  retries: Record<string, () => void>;
  onMove: (id: string, place: PlanPlace) => void;
  onDelete: (task: TaskOut) => void;
  onOpenItem: (itemKey: string) => void;
}

/** The first epic and its first story start open. */
function defaultOpen(roots: PlanNode[]): Set<string> {
  const [epic] = roots;
  if (!epic) return new Set();
  const story = epic.children.find(({ task }) => task.item_type === 'story');
  return new Set(story ? [epic.task.id, story.task.id] : [epic.task.id]);
}

/** The Proposed plan card: the tree with expand, open, drag-and-drop and delete. */
export function PlanTree({ tasks, readOnly, retries, onMove, onDelete, onOpenItem }: Props) {
  const roots = buildPlanTree(tasks);
  const points = pointsById(roots);
  const [open, setOpen] = useState(() => defaultOpen(roots));
  const [activeId, setActiveId] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<PlanNode | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: DRAG_ACTIVATION_DISTANCE_PX } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const rows = visibleRows(roots, open);
  const allIds = allNodes(roots).map(({ task }) => task.id);
  const allOpen = allIds.every((id) => open.has(id));

  function toggle(id: string) {
    setOpen((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }

  function dropStateOf(id: string): DropState {
    if (activeId === null || activeId === id) return 'idle';
    return dropTarget(tasks, activeId, id) ? 'valid' : 'invalid';
  }

  function handleDragEnd({ active, over }: DragEndEvent) {
    setActiveId(null);
    if (!over) return;
    const place = dropTarget(tasks, String(active.id), String(over.id));
    if (!place) return;
    if (place.parentId === over.id) setOpen((current) => new Set(current).add(place.parentId!));
    onMove(String(active.id), place);
  }

  function requestDelete(node: PlanNode) {
    if (node.children.length === 0) return onDelete(node.task);
    setPendingDelete(node);
  }

  return (
    <section className="mt-4 overflow-hidden rounded-card border bg-card shadow-card">
      <div className="flex items-center px-3.5 py-3 text-xs font-medium text-muted-foreground">
        <h2 className="flex-1">{DELIVERY_COPY.proposedPlan}</h2>
        <button
          type="button"
          className="text-primary"
          onClick={() => setOpen(allOpen ? new Set() : new Set(allIds))}
        >
          {allOpen ? DELIVERY_COPY.collapseAll : DELIVERY_COPY.expandAll}
        </button>
      </div>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragStart={({ active }) => setActiveId(String(active.id))}
        onDragEnd={handleDragEnd}
        onDragCancel={() => setActiveId(null)}
      >
        <SortableContext items={rows.map(({ node }) => node.task.id)} strategy={verticalListSortingStrategy}>
          {rows.map(({ node, depth }) => {
            const { id } = node.task;
            return (
              <PlanRow
                key={id}
                node={node}
                depth={depth}
                points={points.get(id) ?? 0}
                open={open.has(id)}
                readOnly={readOnly}
                dropState={dropStateOf(id)}
                retry={retries[id]}
                onToggle={() => toggle(id)}
                onDelete={() => requestDelete(node)}
                onOpen={() => onOpenItem(node.task.item_key)}
              />
            );
          })}
        </SortableContext>
      </DndContext>
      <AlertDialog open={pendingDelete !== null} onOpenChange={(isOpen) => !isOpen && setPendingDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {pendingDelete && DELIVERY_COPY.deleteTitle(pendingDelete.task.item_key, descendantCount(pendingDelete))}
            </AlertDialogTitle>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{DELIVERY_COPY.cancel}</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => pendingDelete && onDelete(pendingDelete.task)}
            >
              {DELIVERY_COPY.delete}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
