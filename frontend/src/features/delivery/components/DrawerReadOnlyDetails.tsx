import type { TaskOut } from '@/types/api';
import { DELIVERY_COPY } from '../constants';
import { SubHeading, TextBlock } from './DrawerParts';

/** The drawer's description, narrative and acceptance criteria when the item is not editable. */
export function DrawerReadOnlyDetails({ task }: { task: TaskOut }) {
  return (
    <>
      <TextBlock label={DELIVERY_COPY.description} text={task.description} />
      <TextBlock label={DELIVERY_COPY.narrative} text={task.narrative} />
      {task.acceptance_criteria.length > 0 && (
        <>
          <SubHeading>{DELIVERY_COPY.acceptanceCriteria}</SubHeading>
          <ul className="mt-1.5 flex list-disc flex-col gap-1 rounded-control bg-muted py-2.5 pr-3 pl-7 marker:text-placeholder">
            {task.acceptance_criteria.map((criterion) => (
              <li key={criterion} className="text-[13px] leading-normal wrap-anywhere">
                {criterion}
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}
