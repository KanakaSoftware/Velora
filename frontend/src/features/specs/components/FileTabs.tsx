import { LoaderCircle } from 'lucide-react';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import type { DocumentSummary } from '@/types/api';

interface Props {
  documents: DocumentSummary[];
  /** Registry name of the open document. */
  selected: string;
  /** Registry name of the document being written, which gets a spinner. */
  activeDoc?: string;
  onSelect: (doc: string) => void;
}

/** The spec file switcher, a segmented control of file names. */
export function FileTabs({ documents, selected, activeDoc, onSelect }: Props) {
  return (
    <Tabs value={selected} onValueChange={onSelect} className="mt-5.5">
      <TabsList className="h-auto group-data-horizontal/tabs:h-auto max-w-full flex-wrap justify-start gap-1 rounded-banner p-1">
        {documents.map(({ doc, file_name }) => (
          <TabsTrigger
            key={doc}
            value={doc}
            className="h-auto flex-none rounded-nav px-3.5 py-1.5 font-mono text-xs font-normal data-active:shadow-segment"
          >
            {doc === activeDoc && <LoaderCircle aria-hidden className="animate-spin" />}
            {file_name}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  );
}
