import type { ConfiguredSection, SettingsBody } from '@/types/api';
import type { ChoiceSpec, FieldSpec, FormValues, SectionSpec } from '../types';

/** Port is the only number in the request bodies (`DatabaseSettingsIn.port`). */
const NUMBER_FIELDS = new Set(['port']);

function choiceSpec(spec: SectionSpec, choice: string): ChoiceSpec {
  return spec.choices.find(({ value }) => value === choice) ?? spec.choices[0];
}

export function choiceFields(spec: SectionSpec, choice: string): readonly FieldSpec[] {
  return choiceSpec(spec, choice).fields;
}

/** The saved choice, or the first one (PostgreSQL, Gemini, Local folder) when nothing usable is saved. */
export function savedChoice(spec: SectionSpec, saved: ConfiguredSection | null): string {
  const value = saved?.[spec.choiceKey];
  return typeof value === 'string' ? choiceSpec(spec, value).value : spec.choices[0].value;
}

/** Form values filled from the section; secrets start empty, since the backend never sends them. */
export function initialValues(spec: SectionSpec, saved: ConfiguredSection | null): FormValues {
  const names = new Set(spec.choices.flatMap(({ fields }) => fields.map(({ name }) => name)));
  const values: FormValues = { [spec.choiceKey]: savedChoice(spec, saved) };
  names.forEach((name) => {
    const value = saved?.[name];
    values[name] = typeof value === 'string' || typeof value === 'number' ? String(value) : '';
  });
  return values;
}

/** The body for the selected choice. Empty fields are left out, so an empty secret keeps the saved one. */
export function buildBody(spec: SectionSpec, values: FormValues): SettingsBody {
  const choice = values[spec.choiceKey];
  const body: SettingsBody = { [spec.choiceKey]: choice, ...spec.choiceBody?.(choice) };
  choiceFields(spec, choice).forEach(({ name, secret }) => {
    const value = secret ? (values[name] ?? '') : (values[name] ?? '').trim();
    if (!value) return;
    body[name] = NUMBER_FIELDS.has(name) ? Number(value) : value;
  });
  return body;
}
