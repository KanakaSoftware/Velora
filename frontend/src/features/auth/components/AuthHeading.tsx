interface AuthHeadingProps {
  eyebrow: string;
  title: string;
  subline?: string;
}

export function AuthHeading({ eyebrow, title, subline }: AuthHeadingProps) {
  return (
    <div className="mb-8 flex flex-col gap-2">
      <p className="font-mono text-xs tracking-widest text-primary">{eyebrow}</p>
      <h1 className="text-auth-heading">{title}</h1>
      {subline && <p className="text-muted-foreground">{subline}</p>}
    </div>
  );
}
