import { ACCEPTED_FILE_EXTENSIONS, COMPOSER_COPY, MAX_UPLOAD_BYTES } from '@/constants/composer';

export interface FileCheck {
  accepted: File[];
  /** Which files were left out and why; `null` when all were accepted. */
  problem: string | null;
}

const NAME_SEPARATOR = ', ';

function hasAcceptedExtension({ name }: File): boolean {
  const lowerName = name.toLowerCase();
  return ACCEPTED_FILE_EXTENSIONS.some((extension) => lowerName.endsWith(extension));
}

const namesOf = (files: File[]) => files.map(({ name }) => name).join(NAME_SEPARATOR);

/** Checks added files by extension and total size with `current`; the backend checks their contents. */
export function checkFiles(added: File[], current: File[]): FileCheck {
  let total = current.reduce((sum, { size }) => sum + size, 0);
  const accepted: File[] = [];
  const tooLarge: File[] = [];
  added.filter(hasAcceptedExtension).forEach((file) => {
    if (total + file.size > MAX_UPLOAD_BYTES) return void tooLarge.push(file);
    total += file.size;
    accepted.push(file);
  });
  const unsupported = added.filter((file) => !hasAcceptedExtension(file));
  const problems = [
    ...(unsupported.length > 0 ? [COMPOSER_COPY.unsupportedFiles(namesOf(unsupported))] : []),
    ...(tooLarge.length > 0 ? [COMPOSER_COPY.tooLargeFiles(namesOf(tooLarge))] : []),
  ];
  return { accepted, problem: problems.join(' ') || null };
}
