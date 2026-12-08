import { cn } from '@/lib/utils';
import type { ActionResult } from '../hooks/useSectionActions';

/** What Test connection or Save ended with, beside the card's buttons. */
export function ResultMessage({ result }: { result: ActionResult | null }) {
  return (
    <span
      role={result && !result.ok ? 'alert' : 'status'}
      className={cn('min-w-40 flex-1 text-sm wrap-anywhere', result?.ok ? 'text-success-text' : 'text-danger-text')}
    >
      {result?.message}
    </span>
  );
}

/** Ollama's warnings after a test or save that passed. */
export function ResultWarnings({ result }: { result: ActionResult | null }) {
  if (!result?.ok) return null;
  return result.warnings.map((warning) => <WarningNote key={warning} text={warning} />);
}

/** An amber note inside a card: a warning, or an unreadable-key note. */
export function WarningNote({ text }: { text: string }) {
  return <p className="rounded-lg bg-warn-soft px-3 py-2.5 text-sm text-warn-soft-foreground">{text}</p>;
}

/** A red note inside a card: why the saved section can't be used. */
export function DangerNote({ text }: { text: string }) {
  return (
    <p role="alert" className="rounded-lg bg-danger-tint px-3 py-2.5 text-sm text-danger-text">
      {text}
    </p>
  );
}
