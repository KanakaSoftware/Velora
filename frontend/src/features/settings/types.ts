import type { SettingsBody, SettingsSectionName } from '@/types/api';

/** A pure check a field's value must pass before sending. */
export type FieldCheck = 'port' | 'httpUrl' | 'providerModel';

export type FieldInput = 'text' | 'textarea';

/** Columns a field takes in the card's 6-column grid. */
export type FieldSpan = 2 | 3 | 4 | 6;

/** One field of a database kind, provider or storage type; `name` is its key in the body and the section. */
export interface FieldSpec {
  name: string;
  label: string;
  input: FieldInput;
  /** Never sent back by the backend; a text secret is a password input. */
  secret?: boolean;
  /** A required secret can still be left empty while a saved one stands in for it. */
  required: boolean;
  /** Required while the saved section can't be read, as no saved secret can stand in. */
  requiredWhenUnreadable?: boolean;
  check?: FieldCheck;
  /** The value must start with it, e.g. a storage URL's `s3://` for the chosen provider. */
  prefix?: string;
  placeholder?: string;
  /** Replaces the generic "keep the saved value" hint of a secret. */
  hint?: string;
  maxLength?: number;
  /** Defaults to the full row. */
  span?: FieldSpan;
  /** Ports, paths, URLs and key IDs read better in the mono font. */
  mono?: boolean;
}

export interface ChoiceSpec {
  value: string;
  label: string;
  fields: readonly FieldSpec[];
}

/** One Settings card: the choice (kind, provider or type) and each choice's fields. */
export interface SectionSpec {
  section: SettingsSectionName;
  title: string;
  /** A line under the title. */
  hint?: string;
  /** Body and section key of the choice: `kind`, `provider` or `type`. */
  choiceKey: string;
  choiceLabel: string;
  choices: readonly ChoiceSpec[];
  /** Extra body keys the choice implies, e.g. storage's `type: cloud` for a cloud provider. */
  choiceBody?: (choice: string) => SettingsBody;
  /** A saved secret stands in for an empty one only while the saved choice is selected. */
  secretsFollowChoice: boolean;
}

/** Form values by field name, plus the choice under `choiceKey`. */
export type FormValues = Record<string, string>;

export type FieldErrors = Record<string, string>;

/** Copy of a dialog shown before a save. */
export interface ConfirmCopy {
  title: string;
  text: string;
  confirm: string;
}
