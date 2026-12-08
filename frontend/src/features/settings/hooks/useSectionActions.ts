import { useState } from 'react';
import type { ConfiguredSection, SettingsBody, SettingsSectionName } from '@/types/api';
import { useSaveDatabaseMutation, useSaveSectionMutation, useTestSectionMutation } from '../api/settingsApi';
import { SETTINGS_COPY } from '../constants';
import { sectionError } from '../lib/validationErrors';
import type { FieldErrors } from '../types';

/** What a Test or Save ended with, shown under the card's buttons. */
export type ActionResult = { ok: true; message: string; warnings: string[] } | { ok: false; message: string };

/** Ollama's warnings on a saved model. */
function warningsOf(section: ConfiguredSection): string[] {
  const { warnings } = section;
  return Array.isArray(warnings) ? warnings : [];
}

/** Test connection and Save for one Settings card. */
export function useSectionActions(section: SettingsSectionName) {
  const [testSection, { isLoading: testing }] = useTestSectionMutation();
  const [saveSection, { isLoading: savingSection }] = useSaveSectionMutation();
  const [saveDatabase, { isLoading: savingDatabase }] = useSaveDatabaseMutation();
  const [result, setResult] = useState<ActionResult | null>(null);
  const [serverErrors, setServerErrors] = useState<FieldErrors>({});
  const savable = section === 'database' ? null : section;

  /** Runs a call and shows its result; resolves with the result, or `null` when the call failed. */
  async function run(call: () => Promise<ActionResult>): Promise<ActionResult | null> {
    clear();
    try {
      const outcome = await call();
      setResult(outcome);
      return outcome;
    } catch (error) {
      const { message, fieldErrors } = sectionError(error);
      setServerErrors(fieldErrors);
      if (message) setResult({ ok: false, message });
      return null;
    }
  }

  const test = (body: SettingsBody) =>
    run(async () => {
      const { ok, error, warnings = [] } = await testSection({ section, body }).unwrap();
      return ok ? { ok, message: SETTINGS_COPY.testOk, warnings } : { ok, message: error ?? SETTINGS_COPY.requestFailed };
    });

  // The database answers only with its state; the setup state and the card's notes show what it means.
  const save = (body: SettingsBody) =>
    run(async () => {
      if (!savable) {
        await saveDatabase(body).unwrap();
        return { ok: true, message: SETTINGS_COPY.saved, warnings: [] };
      }
      const saved = await saveSection({ section: savable, body }).unwrap();
      return { ok: true, message: SETTINGS_COPY.saved, warnings: warningsOf(saved) };
    });

  function clear() {
    setResult(null);
    setServerErrors({});
  }

  return { result, serverErrors, testing, saving: savingSection || savingDatabase, test, save, clear };
}
