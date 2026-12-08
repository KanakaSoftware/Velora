import { useState } from 'react';
import { Pencil } from 'lucide-react';
import { Button } from '@/components/ui/button';
import type { SettingsBody, SettingsSectionName, SettingsSectionOut } from '@/types/api';
import { CHANGE_DATABASE_COPY, SETTINGS_COPY, SWITCH_STORAGE_COPY } from '../constants';
import type { ActionResult } from '../hooks/useSectionActions';
import { normalizeDatabaseField } from '../lib/databaseUrl';
import { configuredSection, isDatabaseSet, isManaged, needsDatabase, sectionError, sectionNotes } from '../lib/sections';
import { isSettled, sectionStatus } from '../lib/sectionStatus';
import { isStorageSwitch } from '../lib/storageSwitch';
import { SECTION_SPECS } from '../sectionSpecs';
import type { ConfirmCopy } from '../types';
import { SettingsCard } from './SettingsCard';
import { SettingsForm } from './SettingsForm';

type ConfirmFor = (body: SettingsBody) => ConfirmCopy | null;

const WAITING_FORM_KEY = 'waiting';
const READY_FORM_KEY = 'ready';

/** Changing a saved database, or moving files to another storage, asks first. */
function confirmFor(name: SettingsSectionName, section: SettingsSectionOut): ConfirmFor | undefined {
  const saved = configuredSection(section);
  if (!saved) return undefined;
  if (name === 'database') return isDatabaseSet(section) ? () => CHANGE_DATABASE_COPY : undefined;
  if (name === 'storage') return (body) => (isStorageSwitch(saved, body) ? SWITCH_STORAGE_COPY : null);
  return undefined;
}

interface Props {
  name: SettingsSectionName;
  section: SettingsSectionOut;
}

/**
 * One Settings card: its status, notes and form, or only the managed note when `.env` sets it.
 * A settled card shows only its header, with Edit.
 */
export function SettingsSection({ name, section }: Props) {
  const spec = SECTION_SPECS[name];
  const [editing, setEditing] = useState(false);
  const settled = isSettled(name, section);
  const collapsed = settled && !editing;
  const card = { id: `settings-${name}`, title: spec.title, hint: spec.hint, status: sectionStatus(name, section) };

  // Ollama's warnings keep the card open so they can be read, even once the refetched section is settled.
  function saved(result: ActionResult) {
    setEditing(result.ok && result.warnings.length > 0);
  }

  if (isManaged(section)) {
    return (
      <SettingsCard {...card}>
        <p className="p-5 text-sm text-muted-foreground">{SETTINGS_COPY.managed}</p>
      </SettingsCard>
    );
  }
  if (collapsed) {
    return (
      <SettingsCard
        {...card}
        action={
          <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(true)}>
            <Pencil aria-hidden />
            {SETTINGS_COPY.edit}
          </Button>
        }
      />
    );
  }
  return (
    <SettingsCard {...card}>
      <SettingsForm
        // Refilled once the first database is saved; other refetches keep what the user typed.
        key={needsDatabase(section) ? WAITING_FORM_KEY : READY_FORM_KEY}
        spec={spec}
        saved={configuredSection(section)}
        error={sectionError(section)}
        notes={sectionNotes(section)}
        disabled={needsDatabase(section)}
        confirmFor={confirmFor(name, section)}
        normalize={name === 'database' ? normalizeDatabaseField : undefined}
        onCancel={settled ? () => setEditing(false) : undefined}
        onSaved={saved}
      />
    </SettingsCard>
  );
}
