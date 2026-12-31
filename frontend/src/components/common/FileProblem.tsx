interface Props {
  /** Which files can't be used and why; nothing is shown for `null`. */
  message: string | null;
}

/** The notice under a file picker about files that weren't added. */
export function FileProblem({ message }: Props) {
  if (!message) return null;
  return (
    <p role="alert" className="mt-2.5 rounded-banner bg-warn-soft px-3.5 py-2.5 text-sm wrap-anywhere text-warn-soft-foreground">
      {message}
    </p>
  );
}
