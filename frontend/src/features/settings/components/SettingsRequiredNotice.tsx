import { Alert, AlertDescription } from '@/components/ui/alert';
import { cn } from '@/lib/utils';
import { OpenSettingsLink } from './OpenSettingsLink';

interface Props {
  /** Why the action is blocked; `null` renders nothing. */
  reason: string | null;
  className?: string;
}

/** The block reason above Start's and New run's composer, with **Open Settings**. */
export function SettingsRequiredNotice({ reason, className }: Props) {
  if (!reason) return null;
  return (
    <Alert className={cn('flex items-center gap-3 rounded-banner border-warn/40 bg-warn-soft', className)}>
      <AlertDescription className="flex-1 text-warn-soft-foreground">{reason}</AlertDescription>
      <OpenSettingsLink />
    </Alert>
  );
}
