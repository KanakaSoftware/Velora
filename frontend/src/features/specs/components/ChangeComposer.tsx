import { useState } from 'react';
import { Paperclip } from 'lucide-react';
import { AttachmentChip } from '@/components/common/AttachmentChip';
import { FileProblem } from '@/components/common/FileProblem';
import { WithReason } from '@/components/common/WithReason';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { COMPOSER_COPY, COMPOSER_TEXT_MAX_HEIGHT } from '@/constants/composer';
import { useFilePicker } from '@/hooks/useFilePicker';
import { attachedFiles } from '@/lib/attachments';
import { cn } from '@/lib/utils';
import type { Attachment } from '@/types/attachments';
import { SPEC_CHANGES_COPY } from '../constants';

interface Props {
  placeholder: string;
  disabled: boolean;
  /** Send also waits for this, while the field stays editable. */
  canSend: boolean;
  /** Why Send is disabled, as its tooltip. */
  blockedReason: string | null;
  /** Files go with a change request, not with an answer. */
  canAttach: boolean;
  /** Resolves to why the files were refused, else `null`. */
  onSend: (text: string, files: File[]) => Promise<string | null>;
}

/** The panel's textarea, files and Send, which needs text or, for a change request, a file. */
export function ChangeComposer({ placeholder, disabled, canSend, blockedReason, canAttach, onSend }: Props) {
  const [text, setText] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const { getRootProps, getInputProps, isDragActive, open, problem, setProblem } = useFilePicker({
    attachments,
    onAdd: (attachment) => setAttachments((current) => [...current, attachment]),
    dialogOnly: !canAttach || disabled,
  });
  const trimmed = text.trim();
  // Files attached before a question opened stay hidden until the next change.
  const usableAttachments = canAttach ? attachments : [];
  const hasContent = trimmed !== '' || usableAttachments.length > 0;

  async function send() {
    setText('');
    if (canAttach) setAttachments([]);
    setProblem(null);
    const refusal = await onSend(trimmed, attachedFiles(usableAttachments));
    if (!refusal) return;
    setText(text);
    setAttachments(attachments);
    setProblem(refusal);
  }

  return (
    <div>
      <div
        {...getRootProps()}
        className={cn(
          'relative flex flex-col gap-2 rounded-card border bg-background px-3 py-2.5',
          isDragActive && 'border-primary',
        )}
      >
        <input {...getInputProps()} />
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
        {usableAttachments.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {usableAttachments.map((attachment) => (
              <AttachmentChip
                key={attachment.id}
                attachment={attachment}
                onRemove={(id) => setAttachments((current) => current.filter((item) => item.id !== id))}
              />
            ))}
          </ul>
        )}
        <div className="flex items-center gap-2">
          {canAttach && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              disabled={disabled}
              title={COMPOSER_COPY.menu.document.hint}
              aria-label={SPEC_CHANGES_COPY.attach}
              onClick={open}
            >
              <Paperclip />
            </Button>
          )}
          <span className="flex-1" />
          <WithReason reason={blockedReason}>
            <Button type="button" disabled={disabled || !canSend || !hasContent} onClick={() => void send()}>
              {SPEC_CHANGES_COPY.send}
            </Button>
          </WithReason>
        </div>
        {isDragActive && (
          <div className="pointer-events-none absolute inset-0 grid place-items-center rounded-card bg-primary-wash/90 font-medium text-primary-soft-foreground">
            {COMPOSER_COPY.dropOverlay}
          </div>
        )}
      </div>
      <FileProblem message={problem} />
    </div>
  );
}
