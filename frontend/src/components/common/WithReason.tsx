import type { ReactElement } from 'react';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';

interface Props {
  /** Why the wrapped control is disabled; `null` renders it as is. */
  reason: string | null;
  children: ReactElement;
}

/** A disabled control's reason as a tooltip. A disabled button fires no pointer events, so a focusable wrapper holds it. */
export function WithReason({ reason, children }: Props) {
  if (!reason) return children;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0}>{children}</span>
      </TooltipTrigger>
      <TooltipContent>{reason}</TooltipContent>
    </Tooltip>
  );
}
