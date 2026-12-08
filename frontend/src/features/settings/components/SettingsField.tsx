import type { ReactNode } from 'react';
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';
import type { SecretOut } from '@/types/api';
import { SETTINGS_COPY } from '../constants';
import { secretPlaceholder } from '../lib/secretRules';
import type { ChoiceSpec, FieldSpan, FieldSpec } from '../types';

/** Browsers don't offer saved logins for these fields. */
const SECRET_AUTOCOMPLETE = 'new-password';
const TEXT_AUTOCOMPLETE = 'off';
const FULL_ROW: FieldSpan = 6;

/** Static class names, so Tailwind finds them. */
const SPAN_CLASSES: Record<FieldSpan, string> = {
  2: 'col-span-2',
  3: 'col-span-3',
  4: 'col-span-4',
  6: 'col-span-6',
};

interface ShellProps {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  className?: string;
  children: ReactNode;
}

/** Label, control, then the error, or the hint when there is no error. */
function FieldShell({ id, label, hint, error, className, children }: ShellProps) {
  return (
    <Field data-invalid={Boolean(error)} className={cn('min-w-0 gap-1.5', className)}>
      <FieldLabel htmlFor={id} className="text-[13px]">
        {label}
      </FieldLabel>
      {children}
      {error ? (
        <FieldError className="text-xs text-danger-text">{error}</FieldError>
      ) : (
        hint && <FieldDescription className="text-xs text-pretty">{hint}</FieldDescription>
      )}
    </Field>
  );
}

interface FieldProps {
  id: string;
  field: FieldSpec;
  value: string;
  /** The saved secret an empty field keeps, for secret fields. */
  saved: SecretOut | null;
  error?: string;
  disabled: boolean;
  onChange: (value: string) => void;
}

/** One field of a Settings card. A saved secret shows as `•••• 3f9a` with the "keep" hint. */
export function SettingsField({ id, field, value, saved, error, disabled, onChange }: FieldProps) {
  const placeholder = field.secret ? secretPlaceholder(saved) || field.placeholder : field.placeholder;
  const hint = field.secret ? (saved ? (field.hint ?? SETTINGS_COPY.secretHint) : undefined) : field.hint;
  const shared = {
    id,
    value,
    placeholder,
    disabled,
    maxLength: field.maxLength,
    'aria-invalid': Boolean(error),
  };

  return (
    <FieldShell
      id={id}
      label={field.label}
      hint={hint}
      error={error}
      className={SPAN_CLASSES[field.span ?? FULL_ROW]}
    >
      {field.input === 'textarea' ? (
        <Textarea
          {...shared}
          className="min-h-30 resize-y font-mono text-xs leading-normal"
          onChange={(event) => onChange(event.target.value)}
        />
      ) : (
        <Input
          {...shared}
          type={field.secret ? 'password' : 'text'}
          autoComplete={field.secret ? SECRET_AUTOCOMPLETE : TEXT_AUTOCOMPLETE}
          className={cn('h-10 px-3', field.mono && 'font-mono text-[13px] md:text-[13px]')}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </FieldShell>
  );
}

interface ChoiceProps {
  id: string;
  label: string;
  value: string;
  choices: readonly ChoiceSpec[];
  disabled: boolean;
  onChange: (value: string) => void;
}

/** The card's kind, provider or type. */
export function ChoiceSelect({ id, label, value, choices, disabled, onChange }: ChoiceProps) {
  return (
    <FieldShell id={id} label={label}>
      <Select value={value} disabled={disabled} onValueChange={onChange}>
        <SelectTrigger id={id} className="w-full px-3 data-[size=default]:h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {choices.map((choice) => (
            <SelectItem key={choice.value} value={choice.value}>
              {choice.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </FieldShell>
  );
}
