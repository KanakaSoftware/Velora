import { FIELD_CHECK_COPY, HTTP_URL_PREFIXES, PORT_MAX, PORT_MIN } from '../constants';
import type { FieldCheck, FieldErrors, FieldSpec, FormValues } from '../types';

const WHOLE_NUMBER = /^\d+$/;

/** The same rules as the backend's validators (`app/schemas/settings.py`). */
const CHECKS: Record<FieldCheck, (value: string) => boolean> = {
  port: (value) => WHOLE_NUMBER.test(value) && Number(value) >= PORT_MIN && Number(value) <= PORT_MAX,
  httpUrl: (value) => HTTP_URL_PREFIXES.some((prefix) => value.startsWith(prefix)),
  providerModel: (value) => value.includes('/'),
};

/** Why `value` can't be sent, or `null`. An empty optional field passes; secrets aren't trimmed. */
export function fieldError(field: FieldSpec, value: string, required: boolean): string | null {
  const given = field.secret ? value : value.trim();
  if (!given) return required ? FIELD_CHECK_COPY.required(field.label) : null;
  if (field.prefix && !given.startsWith(field.prefix)) return FIELD_CHECK_COPY.prefix(field.prefix);
  if (field.check && !CHECKS[field.check](given)) return FIELD_CHECK_COPY[field.check];
  return null;
}

/** Each failing field's message; `isRequired` decides secrets that a saved value can stand in for. */
export function formErrors(
  fields: readonly FieldSpec[],
  values: FormValues,
  isRequired: (field: FieldSpec) => boolean,
): FieldErrors {
  return Object.fromEntries(
    fields.flatMap((field) => {
      const message = fieldError(field, values[field.name] ?? '', isRequired(field));
      return message ? [[field.name, message]] : [];
    }),
  );
}
