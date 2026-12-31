import { MAX_EMBEDDED_IMAGE_MB } from '@/constants/composer';
import type { ChatEntry } from '@/types/api';

/** Says which documents have pictures that weren't read; `null` when there are none. */
export function unreadImagesNote({ unread_images: names = [] }: ChatEntry): string | null {
  if (names.length === 0) return null;
  return `Some pictures in ${names.join(', ')} weren't read. They may be larger than ${MAX_EMBEDDED_IMAGE_MB} MB, or the AI model may not support them.`;
}
