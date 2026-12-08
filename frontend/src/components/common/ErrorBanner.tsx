import type { ReactNode } from 'react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { cn } from '@/lib/utils';

interface Props {
  message: string;
  action?: ReactNode;
  className?: string;
}

/** An inline error with an optional action such as Retry. */
export function ErrorBanner({ message, action, className }: Props) {
  return (
    <Alert
      variant="destructive"
      className={cn('flex items-center gap-3 rounded-banner border-danger-text/20 bg-danger-tint', className)}
    >
      <AlertDescription className="flex-1 text-danger-foreground">{message}</AlertDescription>
      {action}
    </Alert>
  );
}
