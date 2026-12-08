const PARAGRAPH_BREAK = /\n\s*\n/;

export interface QuestionParts {
  /** Pick my Brain's lead-in paragraphs, shown muted above the question. */
  lead: string[];
  question: string;
}

/** The last paragraph is the question; earlier ones are the lead-in. */
export function questionParts(content: string): QuestionParts {
  const paragraphs = content.trim().split(PARAGRAPH_BREAK);
  return { lead: paragraphs.slice(0, -1), question: paragraphs.at(-1) ?? '' };
}
