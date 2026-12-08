import type { ConfiguredSection, SettingsSectionName, SettingsSectionOut } from '@/types/api';
import { SETTINGS_COPY } from '../constants';
import { DATABASE_DEFAULT_PORTS, SECTION_SPECS } from '../sectionSpecs';
import { configuredSection, isDatabaseSet, needsDatabase, sectionError, sectionNotes } from './sections';

/** The status in a card's header: a `pending` pill, a `saved` summary with a dot, or `muted` text. */
export interface SectionStatus {
  tone: 'pending' | 'saved' | 'muted';
  text: string;
}

function text(value: unknown): string {
  return typeof value === 'string' || typeof value === 'number' ? String(value) : '';
}

function choiceLabel(name: SettingsSectionName, choice: unknown): string {
  return SECTION_SPECS[name].choices.find(({ value }) => value === choice)?.label ?? text(choice);
}

function defaultPort(kind: unknown): string {
  const entry = Object.entries(DATABASE_DEFAULT_PORTS).find(([server]) => server === kind);
  return entry ? String(entry[1]) : '';
}

/** `host:port/database`, the SQLite name, or "connection URL"; the URL itself may hold a masked password. */
function databaseDetail(saved: ConfiguredSection): string {
  if (saved.kind === 'sqlite') return text(saved.name);
  if (saved.kind === 'url') return SETTINGS_COPY.connectionUrl;
  return `${text(saved.host)}:${text(saved.port) || defaultPort(saved.kind)}/${text(saved.database)}`;
}

function savedStatus(name: SettingsSectionName, choice: unknown, detail: string): SectionStatus {
  return { tone: 'saved', text: SETTINGS_COPY.summary(choiceLabel(name, choice), detail) };
}

export function sectionStatus(name: SettingsSectionName, section: SettingsSectionOut): SectionStatus | null {
  if (needsDatabase(section)) return { tone: 'muted', text: SETTINGS_COPY.needsDatabase };
  const saved = configuredSection(section);
  if (!saved) return null;
  if (name === 'database') {
    if (!isDatabaseSet(saved)) return { tone: 'pending', text: SETTINGS_COPY.notSet };
    return savedStatus(name, saved.kind, databaseDetail(saved));
  }
  if (name === 'model') {
    return saved.configured === false
      ? { tone: 'pending', text: SETTINGS_COPY.notSet }
      : savedStatus(name, saved.provider, text(saved.model));
  }
  if (saved.is_default === true) return { tone: 'muted', text: SETTINGS_COPY.defaultStorage };
  return savedStatus(name, saved.provider, text(saved.url));
}

/**
 * A card that needs nothing from the user, shown collapsed with Edit: saved, or the default
 * folder, with a readable key and no error. Managed cards and cards that wait for the database aren't.
 */
export function isSettled(name: SettingsSectionName, section: SettingsSectionOut): boolean {
  if (sectionError(section) || sectionNotes(section).length > 0) return false;
  const status = sectionStatus(name, section);
  if (!status) return false;
  return status.tone === 'saved' || (name === 'storage' && configuredSection(section)?.is_default === true);
}
