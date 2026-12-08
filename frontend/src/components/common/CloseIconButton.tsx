import type { ComponentProps } from 'react';
import { X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CLOSE_LABEL } from '@/constants/app';

/** The X button that closes a panel, drawer or dialog; spreads its props so it works under Radix `asChild`. */
export function CloseIconButton(props: ComponentProps<typeof Button>) {
  return (
    <Button type="button" variant="ghost" size="icon-sm" aria-label={CLOSE_LABEL} {...props}>
      <X aria-hidden />
    </Button>
  );
}
