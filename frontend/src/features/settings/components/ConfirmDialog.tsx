import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { SETTINGS_COPY } from '../constants';
import type { ConfirmCopy } from '../types';

interface Props {
  /** The dialog is open while it's set. */
  copy: ConfirmCopy | null;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Asks before a save that changes the database or the storage location. */
export function ConfirmDialog({ copy, onConfirm, onCancel }: Props) {
  return (
    <AlertDialog open={copy !== null} onOpenChange={(open) => !open && onCancel()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{copy?.title}</AlertDialogTitle>
          <AlertDialogDescription>{copy?.text}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{SETTINGS_COPY.cancel}</AlertDialogCancel>
          <AlertDialogAction onClick={onConfirm}>{copy?.confirm}</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
