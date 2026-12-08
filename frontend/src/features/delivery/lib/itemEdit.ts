import type { TaskOut, UpdateTaskBody } from '@/types/api';
import {
  DELIVERY_COPY,
  DESCRIPTION_MAX_LENGTH,
  EDITABLE_FIELDS,
  LINKED_BR_MAX_LENGTH,
  MAX_ACCEPTANCE_CRITERIA,
  PERSONA_MAX_LENGTH,
} from '../constants';
import type { ItemEditErrors, ItemEditField, ItemEditValues } from '../types';
import { pointsError, titleError } from './planValidation';

type TextField = 'description' | 'persona' | 'narrative' | 'linkedBr';
type NullableTextKey = 'description' | 'persona' | 'narrative' | 'linked_br';

const TEXT_FIELDS: Record<TextField, NullableTextKey> = {
  description: 'description',
  persona: 'persona',
  narrative: 'narrative',
  linkedBr: 'linked_br',
};
const TEXT_LIMITS: Partial<Record<TextField, number>> = {
  description: DESCRIPTION_MAX_LENGTH,
  persona: PERSONA_MAX_LENGTH,
  linkedBr: LINKED_BR_MAX_LENGTH,
};

export function itemEditValues(task: TaskOut, pointsEditable: boolean): ItemEditValues {
  return {
    title: task.title,
    points: pointsEditable ? String(task.estimate ?? 0) : null,
    description: task.description ?? '',
    acceptanceCriteria: [...task.acceptance_criteria],
    type: task.type,
    priority: task.priority,
    persona: task.persona ?? '',
    narrative: task.narrative ?? '',
    linkedBr: task.linked_br ?? '',
  };
}

function criteriaOf(values: ItemEditValues): string[] {
  return values.acceptanceCriteria.map((criterion) => criterion.trim()).filter(Boolean);
}

/**
 * One error per field over its backend limit; blank criteria don't count. Only the fields the item's level
 * edits are checked: the form doesn't show the others, so an error there could never be seen or fixed.
 */
export function validateItemEdit(task: TaskOut, values: ItemEditValues): ItemEditErrors {
  const errors: ItemEditErrors = {};
  const invalidTitle = titleError(values.title);
  if (invalidTitle) errors.title = invalidTitle;
  const invalidPoints = values.points === null || !editsField(task, 'points') ? null : pointsError(values.points);
  if (invalidPoints) errors.points = invalidPoints;
  for (const [field, max] of Object.entries(TEXT_LIMITS) as [TextField, number][]) {
    if (editsField(task, field) && values[field].trim().length > max) errors[field] = DELIVERY_COPY.tooLong(max);
  }
  if (editsField(task, 'acceptanceCriteria') && criteriaOf(values).length > MAX_ACCEPTANCE_CRITERIA) {
    errors.acceptanceCriteria = DELIVERY_COPY.tooManyCriteria(MAX_ACCEPTANCE_CRITERIA);
  }
  return errors;
}

/** Whether the item's level edits `field` (`EDITABLE_FIELDS`); points also need an item with no children. */
export function editsField(task: TaskOut, field: ItemEditField): boolean {
  return EDITABLE_FIELDS[task.item_type].includes(field);
}

/** The `PATCH` body: only the fields that changed and that the item's level takes. */
export function changedFields(task: TaskOut, values: ItemEditValues): UpdateTaskBody {
  const body: UpdateTaskBody = {};
  const title = values.title.trim();
  if (title !== task.title) body.title = title;
  const points = values.points === null || !editsField(task, 'points') ? null : Number(values.points.trim());
  if (points !== null && points !== (task.estimate ?? 0)) body.estimate = points;
  for (const [field, key] of Object.entries(TEXT_FIELDS) as [TextField, NullableTextKey][]) {
    if (!editsField(task, field)) continue;
    const next = values[field].trim() || null;
    if (next !== (task[key] || null)) body[key] = next;
  }
  const criteria = criteriaOf(values);
  const sameCriteria =
    criteria.length === task.acceptance_criteria.length &&
    criteria.every((criterion, index) => criterion === task.acceptance_criteria[index]);
  if (editsField(task, 'acceptanceCriteria') && !sameCriteria) body.acceptance_criteria = criteria;
  if (editsField(task, 'type') && values.type !== task.type) body.type = values.type;
  if (editsField(task, 'priority') && values.priority !== task.priority) body.priority = values.priority;
  return body;
}
