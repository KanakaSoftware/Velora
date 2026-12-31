/** Specs copy. */
export const SPECS_COPY = {
  title: 'Specs',
  generated: (timestamp: string) => `Generated ${timestamp}`,
  download: 'Download',
  downloadAll: 'Download all specs',
  downloadAllHint: (zipName: string, count: number) => `${zipName} · ${count} ${count === 1 ? 'file' : 'files'}`,
  individualFiles: 'Individual files',
  fileVersion: (version: number) => `v${version}`,
  downloadFailed: 'Could not download the specs.',
  requestChanges: 'Request changes',
  continueToDelivery: 'Continue to Delivery',
  starting: 'Starting…',
  waitForSpecs: 'Wait until the specs are ready',
  generateFailed: 'Could not start creating the delivery items.',
  writingSpecs: 'Writing the specs…',
  writing: (name: string) => `Writing ${name}…`,
  specsChanged:
    'These specs changed after the delivery items were created. Items linked to changed sections are flagged on the board.',
  documentFailed: 'Could not load this document.',
  diagramFailed: "This diagram couldn't be rendered.",
  diagramTitle: 'Diagram',
  expandDiagram: 'Expand diagram',
  zoomIn: 'Zoom in',
  zoomOut: 'Zoom out',
  resetZoom: 'Reset zoom',
  zoomLevel: (zoom: number) => `${Math.round(zoom * 100)}%`,
  retry: 'Retry',
} as const;

/**
 * Zoom of the expanded diagram, as multiples of its natural size; times in ms.
 * `wheelStep` is per pixel of wheel `deltaY`: a mouse notch (~100px) adds ~0.2, a trackpad event far less.
 */
export const DIAGRAM_ZOOM = { initial: 1, min: 0.5, max: 3, step: 0.25, wheelStep: 0.002, animationTime: 200 } as const;

/** Spec changes panel copy. */
export const SPEC_CHANGES_COPY = {
  title: 'Spec changes',
  changeDivider: (changeNo: number) => `Change ${changeNo}`,
  assistantInitial: 'A',
  specsUpdated: 'Specs updated',
  empty: "Describe a change and we'll update the specs. We may ask a question first.",
  send: 'Send',
  attach: 'Attach files',
  notSent: 'Not sent',
  retry: 'Retry',
  feedbackPlaceholder: 'Describe a change to the spec…',
  answerPlaceholder: 'Answer the question…',
  thinking: 'Thinking…',
  updating: 'Updating the specs…',
  waitForSpecs: 'You can request changes once the specs are ready.',
  finishPlanReview: 'Finish Plan review before requesting changes.',
  // The backend's 409 detail for a failed run.
  runFailed: 'This run failed. Start a new run.',
} as const;

/** File name used when a project name has no letters or digits to slug. */
export const FALLBACK_PROJECT_SLUG = 'project';
