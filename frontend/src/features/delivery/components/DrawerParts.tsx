import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import type { TaskOut } from '@/types/api';
import { DELIVERY_COPY } from '../constants';

export function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </>
  );
}

export function SubHeading({ children }: { children: ReactNode }) {
  return <h3 className="mt-5.5 text-xs font-medium text-muted-foreground">{children}</h3>;
}

export function KeyLink({ itemKey, onOpen }: { itemKey: string; onOpen: (itemKey: string) => void }) {
  return (
    <button
      type="button"
      aria-label={DELIVERY_COPY.openItem(itemKey)}
      className="font-mono text-xs whitespace-nowrap text-primary"
      onClick={() => onOpen(itemKey)}
    >
      {itemKey}
    </button>
  );
}

/** An item as `{key} {title}` on one line: the key never wraps, the title truncates. Opens it when `onOpen` is set. */
export function ItemRef({ item, onOpen }: { item: TaskOut; onOpen?: (itemKey: string) => void }) {
  const content = (
    <>
      <span className={cn('shrink-0 font-mono text-xs', onOpen ? 'text-primary' : 'text-muted-foreground')}>
        {item.item_key}
      </span>
      <span className="min-w-0 truncate">{item.title}</span>
    </>
  );
  if (!onOpen) return <span className="flex min-w-0 items-baseline gap-2">{content}</span>;
  return (
    <button
      type="button"
      aria-label={DELIVERY_COPY.openItem(item.item_key)}
      title={item.title}
      className="flex max-w-full min-w-0 items-baseline gap-2 text-left hover:text-primary"
      onClick={() => onOpen(item.item_key)}
    >
      {content}
    </button>
  );
}

export function TextBlock({ label, text }: { label: string; text: string | null }) {
  if (!text) return null;
  return (
    <>
      <SubHeading>{label}</SubHeading>
      <p className="mt-1.5 text-[13px] leading-normal wrap-anywhere whitespace-pre-line text-ink-soft">{text}</p>
    </>
  );
}
