import { Alert, AlertDescription } from '@/components/ui/alert';
import { RUN_BLOCK_COPY } from '../constants';
import { OpenSettingsLink } from './OpenSettingsLink';

/** Shown on every page while the user's saved database can't be used. */
export function DatabaseUnreachableBanner({ detail }: { detail?: string }) {
  return (
    <Alert className="flex items-center gap-3 rounded-none border-0 border-b border-warn/40 bg-warn-soft px-9 py-2.5">
      <AlertDescription className="flex-1 text-warn-soft-foreground">
        {detail ?? RUN_BLOCK_COPY.databaseUnreachable}
      </AlertDescription>
      <OpenSettingsLink />
    </Alert>
  );
}
