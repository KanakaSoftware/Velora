import { useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { ACCEPTED_FILE_EXTENSIONS } from '@/constants/composer';
import { attachedFiles } from '@/lib/attachments';
import { checkFiles } from '@/lib/uploadRules';
import type { Attachment } from '@/types/attachments';

interface Options {
  attachments: Attachment[];
  onAdd: (attachment: Attachment) => void;
  /** Only the file dialog adds files, not dropping or pasting them. */
  dialogOnly?: boolean;
}

// Only fills the file dialog's filter; checkFiles decides, as browsers leave many of these types unnamed.
const DIALOG_FILTER = { 'application/octet-stream': [...ACCEPTED_FILE_EXTENSIONS] };

/** The one way to add files: the file dialog and drop area, with the rules every upload follows. */
export function useFilePicker({ attachments, onAdd, dialogOnly = false }: Options) {
  const [problem, setProblem] = useState<string | null>(null);
  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    accept: DIALOG_FILTER,
    noClick: true,
    noKeyboard: true,
    noDrag: dialogOnly,
    noPaste: dialogOnly,
    onDrop: (matching, others) => {
      const check = checkFiles([...matching, ...others.map(({ file }) => file)], attachedFiles(attachments));
      setProblem(check.problem);
      check.accepted.forEach((file) => onAdd({ id: crypto.randomUUID(), kind: 'doc', file }));
    },
  });
  return { getRootProps, getInputProps, isDragActive, open, problem, setProblem };
}
