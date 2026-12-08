import { useState } from 'react';
import { CloseIconButton } from '@/components/common/CloseIconButton';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { TypeTag } from '@/components/common/TypeTag';
import { Button } from '@/components/ui/button';
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet';
import { DRAWER_MAX_WIDTH, DRAWER_WIDTH } from '@/constants/layout';
import type { BoardStatus, PlanLevel, SectionOut, TaskOut, UpdateTaskBody } from '@/types/api';
import { DELIVERY_COPY, DRAWER_LABEL_COLUMN, PRIORITY_LABELS, TASK_TYPE_LABELS } from '../constants';
import type { DrawerItem } from '../lib/board';
import { editsField } from '../lib/itemEdit';
import { allNodes, type PlanNode } from '../lib/planTree';
import { DrawerChildItem } from './DrawerChildItem';
import { DetailRow, ItemRef, KeyLink, SubHeading } from './DrawerParts';
import { DrawerReadOnlyDetails } from './DrawerReadOnlyDetails';
import { DrawerSpecContext } from './DrawerSpecContext';
import { ItemEditForm } from './ItemEditForm';
import { StatusSelect } from './StatusSelect';

const CHILDREN_HEADINGS: Record<PlanLevel, string> = {
  epic: DELIVERY_COPY.stories,
  story: DELIVERY_COPY.tasks,
  task: DELIVERY_COPY.subtasks,
  subtask: DELIVERY_COPY.subtasks,
};

interface Props {
  /** The open item, or `undefined` when the drawer is closed. */
  item: DrawerItem | undefined;
  /** The item's tasks (with sub-tasks) or sub-tasks. */
  childNodes: PlanNode[];
  /** Rolled-up points by item id. */
  points: ReadonlyMap<string, number>;
  tasksById: ReadonlyMap<string, TaskOut>;
  sections: SectionOut[];
  projectId: string;
  runId: string;
  /** What gets focus back on close: the board card the item sits under, or the item's own plan row. */
  returnFocusTo: 'card' | 'item';
  /** Board only: shows the Status selects. */
  onStatusChange?: (task: TaskOut, status: BoardStatus) => void;
  /** Plan review draft only: shows the edit form in place of the read-only details. */
  onSaveDetails?: (task: TaskOut, body: UpdateTaskBody) => Promise<boolean>;
  /** Retry of a failed save, shown with an inline error. */
  retry?: () => void;
  /** Plan review only: epics open in the drawer, so the Epic row links to it. */
  epicsOpen?: boolean;
  onOpenItem: (itemKey: string) => void;
  onClose: () => void;
}

/** The item drawer, opened from `?item=` on the Board and in Plan review. */
export function ItemDrawer({
  item,
  childNodes,
  points: pointsOf,
  tasksById,
  sections,
  projectId,
  runId,
  returnFocusTo,
  onStatusChange,
  onSaveDetails,
  retry,
  epicsOpen = false,
  onOpenItem,
  onClose,
}: Props) {
  // Keeps the last item on screen while the drawer animates closed.
  const [shown, setShown] = useState(item);
  if (item && item !== shown) setShown(item);
  if (!shown) return null;
  const { task, epic, parent, points, cardKey } = item ?? shown;
  const returnFocusKey = returnFocusTo === 'card' ? cardKey : task.item_key;
  const listed = allNodes(childNodes);
  const done = listed.filter(({ task: listedTask }) => listedTask.status === 'done').length;
  const dependsOn = task.depends_on.flatMap((id) => tasksById.get(id) ?? []);
  const isEpic = task.item_type === 'epic';
  const childrenHeading = CHILDREN_HEADINGS[task.item_type];
  // Points are entered only on items with nothing under them; the form then replaces the Estimate row.
  const pointsEditable = editsField(task, 'points') && childNodes.length === 0;
  const pointsInForm = onSaveDetails !== undefined && pointsEditable;

  return (
    <Sheet open={item !== undefined} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        showCloseButton={false}
        className="gap-0 overflow-y-auto p-0 shadow-drawer sm:max-w-none"
        style={{ width: DRAWER_WIDTH, maxWidth: DRAWER_MAX_WIDTH }}
        // Opened from the URL there's no trigger, so focus goes back to the card or row itself.
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          document.querySelector<HTMLElement>(`[data-item-key="${CSS.escape(returnFocusKey)}"]`)?.focus();
        }}
      >
        <header className="flex items-center gap-2.5 border-b border-track px-5 py-4">
          <span className="font-mono text-xs text-muted-foreground">{task.item_key}</span>
          <TypeTag type={task.item_type} />
          <span className="flex-1" />
          <SheetClose asChild>
            <CloseIconButton />
          </SheetClose>
        </header>
        <div className="p-5">
          <SheetTitle className="text-xl leading-tight font-semibold tracking-tight">{task.title}</SheetTitle>
          <SheetDescription className="mt-1 text-[12.5px] text-muted-foreground">
            {DELIVERY_COPY.implements(task.spec_refs.length)}
          </SheetDescription>

          <dl
            className="mt-4.5 grid items-center gap-x-3 gap-y-2 text-[13px]"
            style={{ gridTemplateColumns: `${DRAWER_LABEL_COLUMN} minmax(0, 1fr)` }}
          >
            {onStatusChange && task.status && (
              <DetailRow label={DELIVERY_COPY.status}>
                <StatusSelect
                  status={task.status}
                  label={DELIVERY_COPY.status}
                  onChange={(status) => onStatusChange(task, status)}
                />
              </DetailRow>
            )}
            {!pointsInForm && <DetailRow label={DELIVERY_COPY.estimate}>{DELIVERY_COPY.points(points)}</DetailRow>}
            {!isEpic && (
              <DetailRow label={DELIVERY_COPY.epic}>
                <ItemRef item={epic} onOpen={epicsOpen ? onOpenItem : undefined} />
              </DetailRow>
            )}
            {parent && (
              <DetailRow label={DELIVERY_COPY.parent}>
                <ItemRef item={parent} onOpen={onOpenItem} />
              </DetailRow>
            )}
            {dependsOn.length > 0 && (
              <DetailRow label={DELIVERY_COPY.dependsOn}>
                <span className="flex flex-wrap gap-2">
                  {dependsOn.map(({ id, item_key }) => (
                    <KeyLink key={id} itemKey={item_key} onOpen={onOpenItem} />
                  ))}
                </span>
              </DetailRow>
            )}
            {!onSaveDetails && task.type && (
              <DetailRow label={DELIVERY_COPY.type}>{TASK_TYPE_LABELS[task.type]}</DetailRow>
            )}
            {!onSaveDetails && task.priority && <DetailRow label={DELIVERY_COPY.priority}>{PRIORITY_LABELS[task.priority]}</DetailRow>}
            {!onSaveDetails && task.persona && <DetailRow label={DELIVERY_COPY.persona}>{task.persona}</DetailRow>}
            {!onSaveDetails && task.linked_br && (
              <DetailRow label={DELIVERY_COPY.linkedBr}>{task.linked_br}</DetailRow>
            )}
          </dl>

          {retry && (
            <ErrorBanner
              className="mt-4"
              message={DELIVERY_COPY.saveFailed}
              action={
                <Button type="button" variant="outline" size="sm" onClick={retry}>
                  {DELIVERY_COPY.retry}
                </Button>
              }
            />
          )}

          {onSaveDetails ? (
            <ItemEditForm
              key={task.id}
              task={task}
              pointsEditable={pointsEditable}
              onSave={(body) => onSaveDetails(task, body)}
            />
          ) : (
            <DrawerReadOnlyDetails task={task} />
          )}

          {childNodes.length > 0 && (
            <>
              <div className="flex items-baseline">
                <SubHeading>{childrenHeading}</SubHeading>
                <span className="flex-1" />
                <span className="font-mono text-[11.5px] text-muted-foreground">
                  {DELIVERY_COPY.doneCount(done, listed.length)}
                </span>
              </div>
              <ul className="mt-2 flex flex-col gap-1.5">
                {childNodes.map((node) => (
                  <DrawerChildItem
                    key={node.task.id}
                    node={node}
                    nested={false}
                    points={pointsOf}
                    onOpenItem={onOpenItem}
                    onStatusChange={onStatusChange}
                  />
                ))}
              </ul>
            </>
          )}

          <DrawerSpecContext task={task} sections={sections} projectId={projectId} runId={runId} />
        </div>
      </SheetContent>
    </Sheet>
  );
}
