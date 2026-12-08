import type { ReactNode } from 'react';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { OpenSettingsLink } from '@/features/settings/components/OpenSettingsLink';
import type { ChatEntry } from '@/types/api';
import { isModelErrorCode } from '../lib/latestError';

interface Props {
  entry: ChatEntry;
  /** Shown after **Open Settings**, e.g. Retry. */
  action?: ReactNode;
  className?: string;
}

/** An error entry's text, with **Open Settings** when the AI model caused it. */
export function ErrorEntryBanner({ entry, action, className }: Props) {
  const settingsLink = isModelErrorCode(entry.error_code) ? <OpenSettingsLink /> : null;
  return (
    <ErrorBanner
      className={className}
      message={entry.content}
      action={
        settingsLink || action ? (
          <>
            {settingsLink}
            {action}
          </>
        ) : undefined
      }
    />
  );
}
