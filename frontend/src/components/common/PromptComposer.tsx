import { useState, type Ref } from 'react';
import { ArrowRight, Plus } from 'lucide-react';
import { useDropzone, type FileRejection } from 'react-dropzone';
import { useInterval, useMediaQuery } from 'usehooks-ts';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import {
  ACCEPTED_DOC_TYPES,
  COMPOSER_COPY,
  COMPOSER_PLACEHOLDERS,
  COMPOSER_TEXT_MAX_HEIGHT,
  PLACEHOLDER_ROTATE_MS,
} from '@/constants/composer';
import { cn } from '@/lib/utils';
import type { Attachment } from '@/types/attachments';
import { AddSourceMenu } from './AddSourceMenu';
import { AttachmentChip } from './AttachmentChip';

const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)';

interface Props {
  text: string;
  attachments: Attachment[];
  onTextChange: (text: string) => void;
  onAddAttachment: (attachment: Attachment) => void;
  onRemoveAttachment: (id: string) => void;
  onSubmit: () => void;
  textareaRef?: Ref<HTMLTextAreaElement>;
  /** Defaults to the start-a-project placeholders. */
  placeholders?: readonly string[];
  /** Replaces the round arrow button with a text button, e.g. "Start Run 3". */
  sendLabel?: string;
  /** Disables send, e.g. until the settings a run needs are set. */
  disabled?: boolean;
}

/** Cycles through the placeholders; paused while `paused` is true (focus or reduced motion). */
function useRotatingPlaceholder(placeholders: readonly string[], paused: boolean): string {
  const [index, setIndex] = useState(0);
  useInterval(() => setIndex((current) => (current + 1) % placeholders.length), paused ? null : PLACEHOLDER_ROTATE_MS);
  return placeholders[index];
}

/** The description box shared by Start a project and New run. */
export function PromptComposer({
  text,
  attachments,
  onTextChange,
  onAddAttachment,
  onRemoveAttachment,
  onSubmit,
  textareaRef,
  placeholders = COMPOSER_PLACEHOLDERS,
  sendLabel,
  disabled = false,
}: Props) {
  const [focused, setFocused] = useState(false);
  const [hasRejectedFiles, setHasRejectedFiles] = useState(false);
  const reducedMotion = useMediaQuery(REDUCED_MOTION_QUERY);
  const placeholder = useRotatingPlaceholder(placeholders, focused || reducedMotion);

  const hasRepository = attachments.some(({ kind }) => kind === 'repo');
  const canSend = (text.trim().length > 0 || attachments.length > 0) && !disabled;

  function handleDrop(accepted: File[], rejected: FileRejection[]) {
    setHasRejectedFiles(rejected.length > 0);
    accepted.forEach((file) => onAddAttachment({ id: crypto.randomUUID(), kind: 'doc', file }));
  }

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    accept: ACCEPTED_DOC_TYPES,
    noClick: true,
    noKeyboard: true,
    onDrop: handleDrop,
  });

  return (
    <div className="w-full">
      <div className="relative">
        <div
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-1/2 h-[340%] w-[150%] -translate-x-1/2 -translate-y-1/2 bg-[radial-gradient(closest-side,var(--glow),transparent)] blur-3xl"
        />
        <div
          {...getRootProps()}
          className={cn(
            'relative rounded-composer border-[1.5px] bg-card shadow-composer transition-[border-color,box-shadow] focus-within:border-primary',
            isDragActive && 'border-primary',
          )}
        >
          <input {...getInputProps()} />
          <Textarea
            ref={textareaRef}
            value={text}
            onChange={(event) => onTextChange(event.target.value)}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            placeholder={placeholder}
            aria-label={placeholders[0]}
            style={{ maxHeight: COMPOSER_TEXT_MAX_HEIGHT }}
            className="min-h-14 resize-none rounded-b-none rounded-t-composer border-0 bg-transparent px-4.5 pt-4 pb-1 text-[15px] leading-relaxed shadow-none focus-visible:ring-0 dark:bg-transparent"
          />
          {attachments.length > 0 && (
            <ul className="flex flex-wrap gap-1.5 px-3.5 pt-1 pb-2">
              {attachments.map((attachment) => (
                <AttachmentChip key={attachment.id} attachment={attachment} onRemove={onRemoveAttachment} />
              ))}
            </ul>
          )}
          <div className="flex items-center gap-2 px-3 pt-2 pb-3">
            <AddSourceMenu
              hasRepository={hasRepository}
              onAdd={onAddAttachment}
              onPickFiles={open}
              trigger={
                <Button type="button" variant="ghost" title={COMPOSER_COPY.addButtonTitle}>
                  <Plus />
                  {COMPOSER_COPY.addButton}
                </Button>
              }
            />
            <span className="flex-1" />
            {sendLabel ? (
              <Button type="button" className="h-9.5 rounded-full px-4" disabled={!canSend} onClick={onSubmit}>
                {sendLabel}
              </Button>
            ) : (
              <Button
                type="button"
                size="icon"
                className="size-9.5 rounded-full"
                disabled={!canSend}
                onClick={onSubmit}
                title={COMPOSER_COPY.send}
                aria-label={COMPOSER_COPY.send}
              >
                <ArrowRight />
              </Button>
            )}
          </div>
          {isDragActive && (
            <div className="pointer-events-none absolute inset-0 grid place-items-center rounded-composer bg-primary-wash/90 font-medium text-primary-soft-foreground">
              {COMPOSER_COPY.dropOverlay}
            </div>
          )}
        </div>
      </div>
      {hasRejectedFiles && (
        <p role="alert" className="mt-2.5 rounded-banner bg-warn-soft px-3.5 py-2.5 text-sm text-warn-soft-foreground">
          {COMPOSER_COPY.rejectedFiles}
        </p>
      )}
    </div>
  );
}
