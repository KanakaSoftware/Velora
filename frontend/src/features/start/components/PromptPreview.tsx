import { COMPOSER_TEXT_MAX_HEIGHT } from '@/constants/composer';
import { START_COPY } from '../constants';

/** The sent description, scrolling past the composer's height so the controls below stay in view. */
export function PromptPreview({ text }: { text: string }) {
  return (
    <p
      className="mt-3 overflow-y-auto wrap-anywhere whitespace-pre-line text-pretty"
      style={{ maxHeight: COMPOSER_TEXT_MAX_HEIGHT }}
    >
      {text.trim() || START_COPY.noDescription}
    </p>
  );
}
