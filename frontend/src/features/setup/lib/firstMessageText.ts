/** The first message's text: the kept description, else the run's note. */
export function firstMessageText(note: string, description: string): string {
  return description.trim() || note.trim();
}
