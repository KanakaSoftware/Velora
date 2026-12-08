import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import type { ConfiguredSection, SettingsBody } from '@/types/api';
import { SETTINGS_COPY } from '../constants';
import { useSectionActions, type ActionResult } from '../hooks/useSectionActions';
import { formErrors } from '../lib/fieldChecks';
import { buildBody, choiceFields, initialValues } from '../lib/formValues';
import { isFieldRequired, savedSecret } from '../lib/secretRules';
import type { ConfirmCopy, FieldErrors, FieldSpec, FormValues, SectionSpec } from '../types';
import { ConfirmDialog } from './ConfirmDialog';
import { DangerNote, ResultMessage, ResultWarnings, WarningNote } from './ConnectionResult';
import { ChoiceSelect, SettingsField } from './SettingsField';

interface Props {
  spec: SectionSpec;
  /** The section as loaded; `null` when it waits for the database. */
  saved: ConfiguredSection | null;
  /** Why the saved section can't be used, above the notes. */
  error?: string | null;
  /** Warnings at the top of the body, e.g. a saved key can't be read. */
  notes: string[];
  /** The card waits for the database: everything is dimmed and disabled. */
  disabled: boolean;
  /** The dialog to show before saving `body`, or `null` to save at once. */
  confirmFor?: (body: SettingsBody) => ConfirmCopy | null;
  /** Rewrites a field's next value, e.g. to drop `***` from an edited URL. */
  normalize?: (name: string, next: string, loaded: FormValues) => string;
  /** Shown as **Cancel** when the card was opened with Edit; it closes the card and drops the edits. */
  onCancel?: () => void;
  /** After a save that worked, so the card can close. */
  onSaved?: (result: ActionResult) => void;
}

interface PendingSave {
  body: SettingsBody;
  copy: ConfirmCopy;
}

/** A Settings card's body and footer, built from its spec: the choice, its fields, Test connection and Save. */
export function SettingsForm({ spec, saved, error, notes, disabled, confirmFor, normalize, onCancel, onSaved }: Props) {
  const [loaded] = useState(() => initialValues(spec, saved));
  const [values, setValues] = useState(loaded);
  const [checkErrors, setCheckErrors] = useState<FieldErrors>({});
  const [pending, setPending] = useState<PendingSave | null>(null);
  const actions = useSectionActions(spec.section);
  const choice = values[spec.choiceKey];
  const fields = choiceFields(spec, choice);
  const errors = { ...actions.serverErrors, ...checkErrors };
  const locked = disabled || actions.testing || actions.saving;
  const secretOf = (field: FieldSpec) => (field.secret ? savedSecret(spec, saved, choice, field.name) : null);

  function change(name: string, next: string) {
    const value = normalize ? normalize(name, next, loaded) : next;
    setValues((current) => ({ ...current, [name]: value }));
    setCheckErrors({});
    actions.clear();
  }

  /** The body to send, or `null` when a field fails its check (the errors then show). */
  function checkedBody(): SettingsBody | null {
    const unreadable = saved?.readable === false;
    const found = formErrors(fields, values, (field) => isFieldRequired(field, secretOf(field), unreadable));
    setCheckErrors(found);
    return Object.keys(found).length === 0 ? buildBody(spec, values) : null;
  }

  function test() {
    const body = checkedBody();
    if (body) void actions.test(body);
  }

  async function submit(body: SettingsBody) {
    const result = await actions.save(body);
    if (result?.ok) onSaved?.(result);
  }

  function save(event: FormEvent) {
    event.preventDefault();
    const body = checkedBody();
    if (!body) return;
    const copy = confirmFor?.(body) ?? null;
    if (copy) return setPending({ body, copy });
    void submit(body);
  }

  function confirm() {
    if (pending) void submit(pending.body);
    setPending(null);
  }

  const fieldId = (name: string) => `settings-${spec.section}-${name}`;

  return (
    <form noValidate onSubmit={save}>
      <div className={cn('flex flex-col gap-4 p-5', disabled && 'opacity-55')}>
        {error && <DangerNote text={error} />}
        {notes.map((note) => (
          <WarningNote key={note} text={note} />
        ))}
        <ChoiceSelect
          id={fieldId(spec.choiceKey)}
          label={spec.choiceLabel}
          value={choice}
          choices={spec.choices}
          disabled={locked}
          onChange={(next) => change(spec.choiceKey, next)}
        />
        <div className="grid grid-cols-6 gap-4">
          {fields.map((field) => (
            <SettingsField
              key={field.name}
              id={fieldId(field.name)}
              field={field}
              value={values[field.name] ?? ''}
              saved={secretOf(field)}
              error={errors[field.name]}
              disabled={locked}
              onChange={(next) => change(field.name, next)}
            />
          ))}
        </div>
        <ResultWarnings result={actions.result} />
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t px-5 py-3.5">
        <ResultMessage result={actions.result} />
        {onCancel && (
          <Button type="button" variant="ghost" disabled={locked} onClick={onCancel}>
            {SETTINGS_COPY.cancel}
          </Button>
        )}
        <Button type="button" variant="outline" disabled={locked} onClick={test}>
          {SETTINGS_COPY.test}
        </Button>
        <Button type="submit" className="min-w-19" disabled={locked}>
          {actions.saving ? SETTINGS_COPY.saving : SETTINGS_COPY.save}
        </Button>
      </div>
      <ConfirmDialog copy={pending?.copy ?? null} onConfirm={confirm} onCancel={() => setPending(null)} />
    </form>
  );
}
