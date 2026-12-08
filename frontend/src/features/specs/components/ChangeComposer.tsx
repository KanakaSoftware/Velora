import { useState } from 'react';
import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { COMPOSER_TEXT_MAX_HEIGHT } from '@/constants/composer';
import { SPEC_CHANGES_COPY } from '../constants';

interface Props {
  placeholder: string;
  disabled: boolean;
  /** Send also waits for this, while the field stays editable. */
  canSend: boolean;
  /** Why Send is disabled, as its tooltip. */
  blockedReason: string | null;
  onSend: (text: string) => void;
}

/** The panel's textarea and Send, which looks disabled while the field is empty. */
export function ChangeComposer({ placeholder, disabled, canSend, blockedReason, onSend }: Props) {
  const [text, setText] = useState('');
  const trimmed = text.trim();

  function send() {
    onSend(trimmed);
    setText('');
  }

  return (
    <div className="flex flex-col gap-2 rounded-card border bg-background px-3 py-2.5">
      <Textarea
        autoFocus
        style={{ maxHeight: COMPOSER_TEXT_MAX_HEIGHT }}
        className="min-h-14 resize-none border-0 bg-transparent p-0 shadow-none focus-visible:ring-0"
        value={text}
        placeholder={placeholder}
        aria-label={placeholder}
        disabled={disabled}
        onChange={(event) => setText(event.target.value)}
      />
      <div className="self-end">
        <WithReason reason={blockedReason}>
          <Button type="button" disabled={disabled || !canSend || !trimmed} onClick={send}>
            {SPEC_CHANGES_COPY.send}
          </Button>
        </WithReason>
      </div>
    </div>
  );
}
