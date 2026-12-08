import { useState, type ReactNode } from 'react';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { COMPOSER_COPY } from '@/constants/composer';
import type { Attachment } from '@/types/attachments';
import { AddNotesDialog } from './AddNotesDialog';
import { AddRepositoryDialog } from './AddRepositoryDialog';

type OpenDialog = 'notes' | 'repo' | null;

interface Props {
  /** The button that opens the menu. */
  trigger: ReactNode;
  hasRepository: boolean;
  onAdd: (attachment: Attachment) => void;
  /** Opens the file picker. */
  onPickFiles: () => void;
}

/** The "add notes, a document or a repository" menu and its dialogs, shared by the composer and Setup. */
export function AddSourceMenu({ trigger, hasRepository, onAdd, onPickFiles }: Props) {
  const [openDialog, setOpenDialog] = useState<OpenDialog>(null);
  const { menu } = COMPOSER_COPY;

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-70 shadow-menu">
          <DropdownMenuItem hint={menu.notes.hint} onSelect={() => setOpenDialog('notes')}>
            {menu.notes.label}
          </DropdownMenuItem>
          <DropdownMenuItem hint={menu.document.hint} onSelect={onPickFiles}>
            {menu.document.label}
          </DropdownMenuItem>
          <DropdownMenuItem
            hint={hasRepository ? menu.repositoryTaken : menu.repository.hint}
            disabled={hasRepository}
            onSelect={() => setOpenDialog('repo')}
          >
            {menu.repository.label}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <AddNotesDialog
        open={openDialog === 'notes'}
        onOpenChange={(open) => setOpenDialog(open ? 'notes' : null)}
        onAdd={(note) => onAdd({ id: crypto.randomUUID(), kind: 'notes', ...note })}
      />
      <AddRepositoryDialog
        open={openDialog === 'repo'}
        onOpenChange={(open) => setOpenDialog(open ? 'repo' : null)}
        onAdd={(repository) => onAdd({ id: crypto.randomUUID(), kind: 'repo', ...repository })}
      />
    </>
  );
}
