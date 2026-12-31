/** Prompt composer behaviour and copy. */

export const PLACEHOLDER_ROTATE_MS = 3200;
export const COMPOSER_TEXT_MAX_HEIGHT = '240px';

export const COMPOSER_PLACEHOLDERS = [
  "Describe what you're building, in a sentence or two…",
  'Paste meeting notes from a call or a Slack thread…',
  'Drop an FRD or any document onto this box…',
  'Add your repository so we can read the code…',
] as const;

/** Every file type the backend reads; its list is MIME_BY_SUFFIX in `uploads.py`. */
export const ACCEPTED_FILE_EXTENSIONS = [
  '.docx', '.xlsx', '.pdf',
  '.png', '.jpg', '.jpeg', '.webp', '.gif',
  '.md', '.txt', '.csv', '.json', '.yaml', '.yml', '.xml', '.toml', '.ini', '.sql', '.sh',
  '.html', '.css', '.js', '.jsx', '.ts', '.tsx', '.py',
] as const;

const MAX_UPLOAD_MB = 20;
/** All files of one message together, as in the backend. */
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
/** A larger picture inside a Word or Excel file is skipped; MAX_EMBEDDED_IMAGE_BYTES in the backend. */
export const MAX_EMBEDDED_IMAGE_MB = 4;

export const NOTES_FALLBACK_TITLE = 'Meeting notes';

export const SOURCE_TAGS = {
  notes: 'NOTES',
  doc: 'DOC',
  repo: 'REPO',
} as const;

export const COMPOSER_COPY = {
  addButton: 'Add notes, docs or code',
  addButtonTitle: 'Add notes, a document or a repository',
  send: 'Start',
  removeAttachment: 'Remove',
  dropOverlay: 'Drop files to add them',
  unsupportedFiles: (names: string) =>
    `These files can't be added: ${names}. Use Word (.docx), Excel (.xlsx), PDF, images, or text and code files.`,
  tooLargeFiles: (names: string) =>
    `These files don't fit: ${names}. All files in one message can be up to ${MAX_UPLOAD_MB} MB together.`,
  menu: {
    notes: { label: 'Paste meeting notes', hint: 'From a call, Slack or a transcript' },
    document: { label: 'Upload an FRD or document', hint: `Word, Excel, PDF, images, text · up to ${MAX_UPLOAD_MB} MB in total` },
    repository: { label: 'Add a repository', hint: 'Git link · public or private' },
    repositoryTaken: 'One repository per run for now',
  },
} as const;

export const NOTES_DIALOG_COPY = {
  title: 'Add meeting notes',
  description: 'Paste notes from a call, a Slack thread or a transcript. Rough notes are fine.',
  titleLabel: 'Title',
  titlePlaceholder: 'Kickoff call, Oct 12',
  notesLabel: 'Notes',
  notesPlaceholder: 'Paste your notes here',
  cancel: 'Cancel',
  submit: 'Add notes',
} as const;

export const REPO_VISIBILITY = ['public', 'private'] as const;

export const REPO_DIALOG_COPY = {
  title: 'Add a repository',
  description: 'We read the code to ask better questions. Nothing in your repository is changed.',
  linkLabel: 'Repository link',
  linkPlaceholder: 'github.com/northwind/commerce-web',
  branchLabel: 'Branch',
  branchPlaceholder: "Branch (defaults to the repo's default branch)",
  visibilityLabel: 'Who can see it?',
  visibility: {
    public: { label: 'Public', hint: 'Anyone can view it' },
    private: { label: 'Private', hint: 'Needs an access token' },
  },
  tokenLabel: 'Access token',
  tokenPlaceholder: 'Paste your access token',
  tokenHelper: 'Read-only access is enough.',
  invalidLink: 'Use a full repository link, like https://github.com/org/repo.',
  missingToken: 'A private repository needs an access token.',
  cancel: 'Cancel',
  submit: 'Add repository',
} as const;
