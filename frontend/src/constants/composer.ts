/** Prompt composer behaviour and copy. */

export const PLACEHOLDER_ROTATE_MS = 3200;
export const COMPOSER_TEXT_MAX_HEIGHT = '240px';

export const COMPOSER_PLACEHOLDERS = [
  "Describe what you're building, in a sentence or two…",
  'Paste meeting notes from a call or a Slack thread…',
  'Drop an FRD or any document onto this box…',
  'Add your repository so we can read the code…',
] as const;

/** MIME type → extensions, in the shape `react-dropzone` expects. Browsers often leave `.md` untyped, so extensions decide. */
export const ACCEPTED_DOC_TYPES = {
  'application/msword': ['.doc'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
  'application/pdf': ['.pdf'],
  'text/markdown': ['.md'],
  'text/plain': ['.txt'],
} as const;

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
  rejectedFiles: 'Only .doc, .docx, .xlsx, .pdf, .md and .txt files can be added.',
  menu: {
    notes: { label: 'Paste meeting notes', hint: 'From a call, Slack or a transcript' },
    document: { label: 'Upload an FRD or document', hint: '.docx, .xlsx, .pdf, .md · or drop files on the box' },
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
