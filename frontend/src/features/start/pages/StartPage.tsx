import { useRef, useState } from 'react';
import { PromptComposer } from '@/components/common/PromptComposer';
import { Button } from '@/components/ui/button';
import { COMPOSER_MAX_WIDTH } from '@/constants/layout';
import { SettingsRequiredNotice } from '@/features/settings/components/SettingsRequiredNotice';
import { useRunRequirement } from '@/features/settings/hooks/useRunRequirement';
import type { Attachment } from '@/types/attachments';
import { GettingReady } from '../components/GettingReady';
import { EXAMPLES, START_COPY } from '../constants';

/** Start a project (`/app`): the composer, then "Getting it ready" as a second step. */
export default function StartPage() {
  const [text, setText] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [sent, setSent] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  // Start creates the project and its run together, so it needs the run's settings too.
  const runBlock = useRunRequirement();

  if (sent) return <GettingReady text={text} attachments={attachments} onBack={() => setSent(false)} />;

  function pickExample(exampleText: string) {
    setText(exampleText);
    textareaRef.current?.focus();
  }

  return (
    <div className="flex min-h-full flex-col items-center justify-center-safe overflow-clip px-6 pt-12 pb-[12vh]">
      <div className="flex w-full flex-col items-center" style={{ maxWidth: COMPOSER_MAX_WIDTH }}>
        <h1 className="text-center text-[40px] leading-[1.1] font-semibold tracking-[-0.035em]">{START_COPY.heading}</h1>
        <p className="mt-2.5 max-w-135 text-center text-balance text-muted-foreground">{START_COPY.subheading}</p>
        <div className="mt-7 w-full">
          <SettingsRequiredNotice className="mb-3" reason={runBlock.reason} />
          <PromptComposer
            text={text}
            attachments={attachments}
            textareaRef={textareaRef}
            onTextChange={setText}
            onAddAttachment={(attachment) => setAttachments((current) => [...current, attachment])}
            onRemoveAttachment={(id) => setAttachments((current) => current.filter((attachment) => attachment.id !== id))}
            onSubmit={() => setSent(true)}
            disabled={runBlock.blocked}
          />
        </div>
        <div className="mt-7 flex flex-wrap items-center justify-center gap-2">
          <span className="mr-0.5 text-sm text-muted-foreground">{START_COPY.examplesLabel}</span>
          {EXAMPLES.map((example) => (
            <Button
              key={example.label}
              type="button"
              variant="outline"
              className="h-auto rounded-full px-3 py-1.5 text-sm font-normal hover:border-primary hover:text-primary-soft-foreground"
              onClick={() => pickExample(example.text)}
            >
              {example.label}
            </Button>
          ))}
        </div>
      </div>
    </div>
  );
}
