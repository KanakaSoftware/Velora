import type { ConfiguredSection, SecretOut } from '@/types/api';
import { SECRET_DOTS } from '../constants';
import type { FieldSpec, SectionSpec } from '../types';
import { isSecretOut } from './sections';

/**
 * The saved secret that an empty field would keep, or `null`. It doesn't apply when the
 * section can't be read, or, for sections whose secrets follow the choice, once another choice is selected:
 * the backend would send the saved OpenAI key to Anthropic.
 */
export function savedSecret(
  spec: SectionSpec,
  saved: ConfiguredSection | null,
  choice: string,
  name: string,
): SecretOut | null {
  if (!saved || saved.readable === false) return null;
  if (spec.secretsFollowChoice && saved[spec.choiceKey] !== choice) return null;
  const value = saved[name];
  return isSecretOut(value) && value.set ? value : null;
}

/** `•••• 3f9a`, `••••` when the backend sends no last 4, or nothing when no secret is saved. */
export function secretPlaceholder(secret: SecretOut | null): string {
  if (!secret) return '';
  return secret.last4 ? `${SECRET_DOTS} ${secret.last4}` : SECRET_DOTS;
}

/** A required secret may be left empty only while a saved one stands in for it. */
export function isFieldRequired(field: FieldSpec, secret: SecretOut | null, unreadable = false): boolean {
  if (unreadable && field.requiredWhenUnreadable) return true;
  return field.secret ? field.required && secret === null : field.required;
}
