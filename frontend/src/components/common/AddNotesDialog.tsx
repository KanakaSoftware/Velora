import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { NOTES_DIALOG_COPY } from '@/constants/composer';

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdd: (note: { title: string; text: string }) => void;
}

/** Add-notes form, mounted only while the dialog is open so each opening starts empty. */
function NotesForm({ onAdd, onCancel }: { onAdd: Props['onAdd']; onCancel: () => void }) {
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const canAdd = text.trim().length > 0;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canAdd) return;
    onAdd({ title: title.trim(), text: text.trim() });
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="notes-title">{NOTES_DIALOG_COPY.titleLabel}</Label>
        <Input
          id="notes-title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder={NOTES_DIALOG_COPY.titlePlaceholder}
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="notes-text">{NOTES_DIALOG_COPY.notesLabel}</Label>
        <Textarea
          id="notes-text"
          autoFocus
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={NOTES_DIALOG_COPY.notesPlaceholder}
          className="max-h-72 min-h-36"
        />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          {NOTES_DIALOG_COPY.cancel}
        </Button>
        <Button type="submit" disabled={!canAdd}>
          {NOTES_DIALOG_COPY.submit}
        </Button>
      </DialogFooter>
    </form>
  );
}

/** "Add meeting notes". */
export function AddNotesDialog({ open, onOpenChange, onAdd }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{NOTES_DIALOG_COPY.title}</DialogTitle>
          <DialogDescription>{NOTES_DIALOG_COPY.description}</DialogDescription>
        </DialogHeader>
        <NotesForm
          onAdd={(note) => {
            onAdd(note);
            onOpenChange(false);
          }}
          onCancel={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}
