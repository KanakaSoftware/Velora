/** Saves a blob through a temporary link, as the browser's download of `fileName`. */
export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.append(link);
  link.click();
  link.remove();
  // Some browsers read the URL after `click()` returns, so it is revoked on the next task.
  setTimeout(() => URL.revokeObjectURL(url));
}
