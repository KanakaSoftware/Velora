import { ChevronDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import type { DocumentSummary } from '@/types/api';
import { SPECS_COPY } from '../constants';

interface Props {
  documents: DocumentSummary[];
  zipName: string;
  onDownloadAll: () => void;
  onDownloadFile: (document: DocumentSummary) => void;
}

/** The Download menu: all specs as a zip, or one file at its latest version. */
export function DownloadMenu({ documents, zipName, onDownloadAll, onDownloadFile }: Props) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="outline" size="lg" disabled={documents.length === 0}>
          {SPECS_COPY.download}
          <ChevronDown aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-75 rounded-card shadow-menu">
        <DropdownMenuItem hint={SPECS_COPY.downloadAllHint(zipName, documents.length)} onSelect={onDownloadAll}>
          <span className="font-semibold">{SPECS_COPY.downloadAll}</span>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="text-xs text-muted-foreground">{SPECS_COPY.individualFiles}</DropdownMenuLabel>
        {documents.map((document) => (
          <DropdownMenuItem key={document.doc} onSelect={() => onDownloadFile(document)}>
            <span className="flex-1 font-mono text-sm">{document.file_name}</span>
            <span className="font-mono text-xs text-muted-foreground">
              {SPECS_COPY.fileVersion(document.latest_version)}
            </span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
