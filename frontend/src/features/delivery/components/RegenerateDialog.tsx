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
import { DELIVERY_COPY } from '../constants';

interface Props {
  /** The backend's `confirm_required` detail; the dialog is open while it's set. */
  detail: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Confirms a Regenerate that would replace edited or moved items. */
export function RegenerateDialog({ detail, onConfirm, onCancel }: Props) {
  return (
    <AlertDialog open={detail !== null} onOpenChange={(open) => !open && onCancel()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{DELIVERY_COPY.regenerate}</AlertDialogTitle>
          <AlertDialogDescription>{detail}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{DELIVERY_COPY.cancel}</AlertDialogCancel>
          <AlertDialogAction onClick={onConfirm}>{DELIVERY_COPY.regenerate}</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
