import { ChevronDown, ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { QUESTIONS_COPY } from '../constants';
import { questionParts } from '../lib/questionParts';

export interface HistoryItem {
  key: number;
  question: string;
  answer: string;
  /** Muted lines under the answer: what it saved, why it saved nothing, or that it stopped the questions. */
  notes: string[];
}

/** "Answered so far": question and answer pairs, newest first, closed by default. */
export function AnsweredHistory({ items }: { items: HistoryItem[] }) {
  const [open, setOpen] = useState(false);
  if (items.length === 0) return null;

  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mt-8 overflow-hidden rounded-card border bg-card">
      <CollapsibleTrigger className="flex w-full items-center gap-2.5 px-4.5 py-3.5 text-left hover:bg-muted/50">
        <span className="font-semibold">{QUESTIONS_COPY.answeredSoFar}</span>
        <span className="rounded-full bg-muted px-2 text-xs font-medium text-muted-foreground">{items.length}</span>
        <span className="flex-1" />
        <span className="flex items-center gap-1 text-sm text-muted-foreground">
          {open ? QUESTIONS_COPY.hide : QUESTIONS_COPY.show}
          {open ? <ChevronDown aria-hidden className="size-4" /> : <ChevronRight aria-hidden className="size-4" />}
        </span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul>
          {items.map(({ key, question, answer, notes }, index) => (
            <li key={key} className="flex gap-3 border-t px-4.5 py-3.5">
              {/* Newest first, so number by the order asked. */}
              <span className="w-5 shrink-0 text-sm leading-snug text-muted-foreground tabular-nums">
                {items.length - index}
              </span>
              <div className="min-w-0">
                <p className="text-sm leading-snug text-pretty">{questionParts(question).question}</p>
                <p className="mt-2 max-h-40 overflow-y-auto rounded-md bg-muted px-3 py-2 text-sm leading-normal text-pretty wrap-anywhere">{answer}</p>
                {notes.map((note) => (
                  <p key={note} className="mt-1.5 text-sm text-muted-foreground">
                    {note}
                  </p>
                ))}
              </div>
            </li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}
