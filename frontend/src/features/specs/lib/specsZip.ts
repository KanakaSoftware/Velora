import JSZip from 'jszip';

export interface SpecFile {
  fileName: string;
  markdown: string;
}

/** A zip of the given files, each at the archive's root. */
export function buildSpecsZip(files: SpecFile[]): Promise<Blob> {
  const zip = new JSZip();
  files.forEach(({ fileName, markdown }) => zip.file(fileName, markdown));
  return zip.generateAsync({ type: 'blob' });
}
