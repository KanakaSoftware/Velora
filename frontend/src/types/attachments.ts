/** A source added in a composer before it is sent. */
export type Attachment = NotesAttachment | DocAttachment | RepoAttachment;

export interface NotesAttachment {
  id: string;
  kind: 'notes';
  /** Empty when the user gave no title. */
  title: string;
  text: string;
}

export interface DocAttachment {
  id: string;
  kind: 'doc';
  file: File;
}

export interface RepoAttachment {
  id: string;
  kind: 'repo';
  /** Chip name, e.g. `commerce-web`. */
  name: string;
  url: string;
  branch?: string;
  token?: string;
}

export type AttachmentKind = Attachment['kind'];
