import type { ConfiguredSection, ManagedSection, NeedsDatabaseSection, SecretOut, SettingsSectionOut } from '@/types/api';
import { SETTINGS_COPY } from '../constants';

export function isManaged(section: SettingsSectionOut): section is ManagedSection {
  return 'managed_by_config' in section && section.managed_by_config === true;
}

export function needsDatabase(section: SettingsSectionOut): section is NeedsDatabaseSection {
  return 'needs_database' in section;
}

/** The section's fields, or `null` when it is set in `.env` or waits for the database. */
export function configuredSection(section: SettingsSectionOut): ConfiguredSection | null {
  return isManaged(section) || needsDatabase(section) ? null : section;
}

export function isSecretOut(value: unknown): value is SecretOut {
  return typeof value === 'object' && value !== null && 'set' in value;
}

/** A saved database is recognised by its `kind`: the backend sends no `configured: true`. */
export function isDatabaseSet(section: SettingsSectionOut): boolean {
  return configuredSection(section)?.kind !== undefined;
}

/** The backend's reason the saved section can't be used, shown at the top of the card. */
export function sectionError(section: SettingsSectionOut): string | null {
  const error = configuredSection(section)?.error;
  return typeof error === 'string' ? error : null;
}

/**
 * The warnings shown at the top of a card's form. The header shows the rest. A section with an
 * `error` shows only that, as it already says what's wrong.
 */
export function sectionNotes(section: SettingsSectionOut): string[] {
  const saved = configuredSection(section);
  if (!saved || sectionError(section)) return [];
  return saved.readable === false ? [SETTINGS_COPY.unreadable] : [];
}
