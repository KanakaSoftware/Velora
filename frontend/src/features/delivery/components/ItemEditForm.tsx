import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Check, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Field, FieldError, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { PRIORITIES, TASK_TYPES, type TaskOut, type UpdateTaskBody } from '@/types/api';
import { DELIVERY_COPY, PRIORITY_LABELS, SAVED_NOTE_MS, TASK_TYPE_LABELS } from '../constants';
import { changedFields, editsField, itemEditValues, validateItemEdit } from '../lib/itemEdit';
import type { ItemEditErrors, ItemEditField, ItemEditValues } from '../types';

/** Select value for "no type" and "no priority"; Radix Select can't hold an empty string. */
const NO_VALUE = 'none';

type TextField = 'title' | 'description' | 'persona' | 'narrative' | 'linkedBr';

interface Props {
  task: TaskOut;
  /** Only items with no children take points; the others show the rolled-up total read-only. */
  pointsEditable: boolean;
  /** Resolves `true` once the backend has saved, `false` when saving failed (the drawer then shows Retry). */
  onSave: (body: UpdateTaskBody) => Promise<boolean>;
}

interface OptionSelectProps<T extends string> {
  id: string;
  label: string;
  value: T | null;
  options: readonly T[];
  labels: Record<T, string>;
  noneLabel: string;
  onChange: (value: T | null) => void;
}

/** A fixed-list field with a "none" option first, e.g. Type or Priority. */
function OptionSelect<T extends string>({ id, label, value, options, labels, noneLabel, onChange }: OptionSelectProps<T>) {
  return (
    <EditField id={id} label={label}>
      <Select value={value ?? NO_VALUE} onValueChange={(next) => onChange(options.find((option) => option === next) ?? null)}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_VALUE}>{noneLabel}</SelectItem>
          {options.map((option) => (
            <SelectItem key={option} value={option}>
              {labels[option]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </EditField>
  );
}

function EditField({ id, label, error, children }: { id: string; label: string; error?: string; children: ReactNode }) {
  return (
    <Field data-invalid={Boolean(error)} className="gap-1.5">
      <FieldLabel htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </FieldLabel>
      {children}
      {error && <FieldError className="text-xs text-danger-text">{error}</FieldError>}
    </Field>
  );
}

/** The drawer's edit form for a draft item: one `PATCH` with the changed fields. */
export function ItemEditForm({ task, pointsEditable, onSave }: Props) {
  const [values, setValues] = useState<ItemEditValues>(() => itemEditValues(task, pointsEditable));
  const [errors, setErrors] = useState<ItemEditErrors>({});
  // Stable React keys, parallel to `values.acceptanceCriteria`, so removing a row keeps the others' state.
  const nextCriterionKey = useRef(0);
  const newCriterionKeys = (count: number) => Array.from({ length: count }, () => nextCriterionKey.current++);
  const [criterionKeys, setCriterionKeys] = useState(() => newCriterionKeys(values.acceptanceCriteria.length));
  const [saved, setSaved] = useState(false);
  const shows = (field: ItemEditField) => editsField(task, field);
  const changes = changedFields(task, values);
  const dirty = Object.keys(changes).length > 0;

  // "Saved" shows for a moment after the backend confirms, and goes as soon as anything is typed.
  useEffect(() => {
    if (!saved) return;
    const timer = setTimeout(() => setSaved(false), SAVED_NOTE_MS);
    return () => clearTimeout(timer);
  }, [saved]);

  function set<K extends keyof ItemEditValues>(field: K, value: ItemEditValues[K]) {
    setSaved(false);
    const next = { ...values, [field]: value };
    setValues(next);
    // Errors first show on Save; after that they follow every change, so a fixed field clears at once.
    if (Object.keys(errors).length > 0) setErrors(validateItemEdit(task, next));
  }

  function setCriterion(index: number, value: string) {
    set('acceptanceCriteria', values.acceptanceCriteria.map((criterion, n) => (n === index ? value : criterion)));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const invalid = validateItemEdit(task, values);
    setErrors(invalid);
    if (Object.keys(invalid).length > 0 || !dirty) return;
    setSaved(await onSave(changes));
  }

  function addCriterion() {
    set('acceptanceCriteria', [...values.acceptanceCriteria, '']);
    const added = newCriterionKeys(1);
    setCriterionKeys((keys) => [...keys, ...added]);
  }

  function removeCriterion(index: number) {
    set('acceptanceCriteria', values.acceptanceCriteria.filter((_, n) => n !== index));
    setCriterionKeys((keys) => keys.filter((_, n) => n !== index));
  }

  function cancel() {
    const reset = itemEditValues(task, pointsEditable);
    setValues(reset);
    setCriterionKeys(newCriterionKeys(reset.acceptanceCriteria.length));
    setErrors({});
  }

  function textInput(field: TextField, label: string) {
    const id = `item-${field}`;
    return (
      <EditField id={id} label={label} error={errors[field]}>
        <Input
          id={id}
          aria-invalid={Boolean(errors[field])}
          value={values[field]}
          onChange={(event) => set(field, event.target.value)}
        />
      </EditField>
    );
  }

  function textArea(field: TextField, label: string) {
    const id = `item-${field}`;
    return (
      <EditField id={id} label={label} error={errors[field]}>
        <Textarea
          id={id}
          aria-invalid={Boolean(errors[field])}
          className="text-[13px]"
          value={values[field]}
          onChange={(event) => set(field, event.target.value)}
        />
      </EditField>
    );
  }

  return (
    <form className="mt-5.5 flex flex-col gap-4" onSubmit={(event) => void submit(event)}>
      {textInput('title', DELIVERY_COPY.titleLabel)}
      {shows('points') && values.points !== null && (
        <EditField id="item-points" label={DELIVERY_COPY.pointsLabel} error={errors.points}>
          <Input
            id="item-points"
            inputMode="decimal"
            aria-invalid={Boolean(errors.points)}
            className="w-24 font-mono"
            value={values.points}
            onChange={(event) => set('points', event.target.value)}
          />
        </EditField>
      )}
      {textArea('description', DELIVERY_COPY.description)}
      {shows('narrative') && textArea('narrative', DELIVERY_COPY.narrative)}
      {shows('persona') && textInput('persona', DELIVERY_COPY.persona)}
      {shows('linkedBr') && textInput('linkedBr', DELIVERY_COPY.linkedBr)}
      {shows('type') && (
        <OptionSelect
          id="item-type"
          label={DELIVERY_COPY.type}
          value={values.type}
          options={TASK_TYPES}
          labels={TASK_TYPE_LABELS}
          noneLabel={DELIVERY_COPY.noType}
          onChange={(type) => set('type', type)}
        />
      )}
      {shows('priority') && (
        <OptionSelect
          id="item-priority"
          label={DELIVERY_COPY.priority}
          value={values.priority}
          options={PRIORITIES}
          labels={PRIORITY_LABELS}
          noneLabel={DELIVERY_COPY.noPriority}
          onChange={(priority) => set('priority', priority)}
        />
      )}

      {shows('acceptanceCriteria') && (
        <fieldset className="flex flex-col gap-1.5">
          <legend className="mb-1.5 text-xs font-medium text-muted-foreground">{DELIVERY_COPY.acceptanceCriteria}</legend>
          {values.acceptanceCriteria.map((criterion, index) => (
            <div key={criterionKeys[index]} className="flex items-center gap-2">
              <Input
                aria-label={DELIVERY_COPY.criterionLabel(index + 1)}
                value={criterion}
                onChange={(event) => setCriterion(index, event.target.value)}
              />
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                aria-label={DELIVERY_COPY.removeCriterion(index + 1)}
                className="text-placeholder hover:bg-danger-tint hover:text-danger-text"
                onClick={() => removeCriterion(index)}
              >
                <X aria-hidden />
              </Button>
            </div>
          ))}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="self-start text-primary"
            onClick={addCriterion}
          >
            {DELIVERY_COPY.addCriterion}
          </Button>
          {errors.acceptanceCriteria && (
            <p role="alert" className="text-xs text-danger-text">
              {errors.acceptanceCriteria}
            </p>
          )}
        </fieldset>
      )}

      <div className="flex items-center gap-2">
        <Button type="submit" size="sm" disabled={!dirty}>
          {DELIVERY_COPY.save}
        </Button>
        <Button type="button" size="sm" variant="ghost" className="text-muted-foreground" disabled={!dirty} onClick={cancel}>
          {DELIVERY_COPY.cancel}
        </Button>
        {saved && (
          <span role="status" className="flex items-center gap-1 text-xs text-muted-foreground">
            <Check aria-hidden className="size-3.5 text-primary" />
            {DELIVERY_COPY.saved}
          </span>
        )}
      </div>
    </form>
  );
}
