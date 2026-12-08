import type { ConfiguredSection, SettingsBody } from '@/types/api';
import { STORAGE_LOCATION_FIELDS, type StorageChoice } from '../constants';
import { SECTION_SPECS } from '../sectionSpecs';
import { savedChoice } from './formValues';

const STORAGE_SPEC = SECTION_SPECS.storage;

/**
 * Whether saving `body` moves files to another place, so earlier documents won't open.
 * A new secret alone doesn't; local storage, saved or the default, is one place.
 */
export function isStorageSwitch(current: ConfiguredSection, body: SettingsBody): boolean {
  const choice = savedChoice(STORAGE_SPEC, current) as StorageChoice;
  if (body[STORAGE_SPEC.choiceKey] !== choice) return true;
  return STORAGE_LOCATION_FIELDS[choice].some((name) => String(current[name] ?? '') !== String(body[name] ?? ''));
}
