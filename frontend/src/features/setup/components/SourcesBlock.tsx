import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { AddSourceMenu } from '@/components/common/AddSourceMenu';
import { SourceRow } from '@/components/common/SourceRow';
import { Button } from '@/components/ui/button';
import { ACCEPTED_DOC_TYPES, COMPOSER_COPY } from '@/constants/composer';
import { attachmentLabel } from '@/lib/attachments';
import type { Attachment } from '@/types/attachments';
import { SETUP_COPY } from '../constants';
import type { SentSource } from '../lib/sentSources';

interface Props {
  helper: string;
  /** Editable before the first message: the sources added on this page. */
  editable: boolean;
  description: string;
  attachments: Attachment[];
  onAdd: (attachment: Attachment) => void;
  onRemove: (id: string) => void;
  onClearDescription: () => void;
  /** Read-only after the first message: the request entry's sources. */
  sent: SentSource[];
}

/** "What should we read?": the run's sources, editable only while the run is `created`. */
export function SourcesBlock({
  helper,
  editable,
  description,
  attachments,
  onAdd,
  onRemove,
  onClearDescription,
  sent,
}: Props) {
  const [hasRejectedFiles, setHasRejectedFiles] = useState(false);
  const { getInputProps, open } = useDropzone({
    accept: ACCEPTED_DOC_TYPES,
    noClick: true,
    noDrag: true,
    noKeyboard: true,
    onDrop: (accepted, rejected) => {
      setHasRejectedFiles(rejected.length > 0);
      accepted.forEach((file) => onAdd({ id: crypto.randomUUID(), kind: 'doc', file }));
    },
  });

  const hasDescription = description.trim().length > 0;
  const rows = editable
    ? [
        ...(hasDescription
          ? [{ key: 'description', kind: 'notes' as const, name: SETUP_COPY.descriptionRow, onRemove: onClearDescription }]
          : []),
        ...attachments.map((attachment) => ({
          key: attachment.id,
          kind: attachment.kind,
          name: attachmentLabel(attachment),
          onRemove: () => onRemove(attachment.id),
        })),
      ]
    : sent.map(({ kind, name }) => ({ key: `${kind}:${name}`, kind, name, onRemove: undefined }));

  return (
    <section className="mt-9">
      <div className="flex items-end gap-3">
        <div className="flex-1">
          <h2 className="text-base font-semibold">{SETUP_COPY.sourcesHeading}</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">{helper}</p>
        </div>
        {editable && (
          <>
            <input {...getInputProps()} />
            <AddSourceMenu
              hasRepository={attachments.some(({ kind }) => kind === 'repo')}
              onAdd={onAdd}
              onPickFiles={open}
              trigger={
                <Button type="button" variant="outline">
                  <Plus aria-hidden />
                  {SETUP_COPY.add}
                </Button>
              }
            />
          </>
        )}
      </div>
      <div className="mt-3 overflow-hidden rounded-card border bg-card">
        {rows.length === 0 ? (
          <p className="px-4 py-5 text-center text-sm text-muted-foreground">{SETUP_COPY.empty}</p>
        ) : (
          <ul>
            {rows.map(({ key, kind, name, onRemove: remove }) => (
              <SourceRow key={key} kind={kind} name={name} onRemove={remove} />
            ))}
          </ul>
        )}
      </div>
      {hasRejectedFiles && (
        <p role="alert" className="mt-2.5 rounded-banner bg-warn-soft px-3.5 py-2.5 text-sm text-warn-soft-foreground">
          {COMPOSER_COPY.rejectedFiles}
        </p>
      )}
    </section>
  );
}
