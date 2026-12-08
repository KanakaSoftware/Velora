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
import { PROJECT_COPY } from '../constants';

interface Props {
  open: boolean;
  projectName: string;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Asks before deleting a project. */
export function DeleteProjectDialog({ open, projectName, onConfirm, onCancel }: Props) {
  return (
    <AlertDialog open={open} onOpenChange={(isOpen) => !isOpen && onCancel()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{PROJECT_COPY.deleteTitle(projectName)}</AlertDialogTitle>
          <AlertDialogDescription>{PROJECT_COPY.deleteText}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{PROJECT_COPY.cancel}</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={onConfirm}>
            {PROJECT_COPY.deleteConfirm}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
