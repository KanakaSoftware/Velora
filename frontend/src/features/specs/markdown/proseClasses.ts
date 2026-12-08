// Prose styles for generated spec documents. The `--spec-*` variables are set by `SpecMarkdown`.
export const PROSE_CLASSES = [
  'prose max-w-none text-spec-body text-foreground',
  'prose-headings:text-foreground prose-headings:scroll-mt-(--spec-heading-scroll-margin)',
  'prose-h1:mb-0 prose-h1:border-b prose-h1:pb-3.5 prose-h1:text-spec-h1',
  'prose-h2:mt-9 prose-h2:mb-0 prose-h2:border-b prose-h2:pb-2 prose-h2:text-spec-h2',
  'prose-p:mt-3.5 prose-p:text-pretty',
  'prose-th:min-w-(--spec-table-cell-min-width) prose-td:min-w-(--spec-table-cell-min-width)',
  'prose-code:before:content-none prose-code:after:content-none',
  '[&_:not(pre)>code]:rounded [&_:not(pre)>code]:bg-muted [&_:not(pre)>code]:px-1 [&_:not(pre)>code]:font-normal',
].join(' ');
