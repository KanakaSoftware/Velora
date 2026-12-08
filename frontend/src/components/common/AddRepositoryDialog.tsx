import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { REPO_DIALOG_COPY, REPO_VISIBILITY } from '@/constants/composer';
import { parseRepoLink, type RepoLink } from '@/lib/parseRepoLink';

type Visibility = (typeof REPO_VISIBILITY)[number];

export interface RepositoryInput extends RepoLink {
  branch?: string;
  token?: string;
}

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdd: (repository: RepositoryInput) => void;
}

function RepositoryForm({ onAdd, onCancel }: { onAdd: Props['onAdd']; onCancel: () => void }) {
  const [link, setLink] = useState('');
  const [branch, setBranch] = useState('');
  const [visibility, setVisibility] = useState<Visibility>('public');
  const [token, setToken] = useState('');
  const [attempted, setAttempted] = useState(false);

  const parsed = parseRepoLink(link);
  const isPrivate = visibility === 'private';
  const trimmedToken = token.trim();
  const linkError = attempted && !parsed ? REPO_DIALOG_COPY.invalidLink : null;
  const tokenError = attempted && isPrivate && !trimmedToken ? REPO_DIALOG_COPY.missingToken : null;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setAttempted(true);
    if (!parsed || (isPrivate && !trimmedToken)) return;
    onAdd({ ...parsed, branch: branch.trim() || undefined, token: isPrivate ? trimmedToken : undefined });
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="repo-link">{REPO_DIALOG_COPY.linkLabel}</Label>
        <Input
          id="repo-link"
          autoFocus
          value={link}
          onChange={(event) => setLink(event.target.value)}
          placeholder={REPO_DIALOG_COPY.linkPlaceholder}
          aria-invalid={Boolean(linkError)}
          aria-describedby={linkError ? 'repo-link-error' : undefined}
          className="font-mono"
        />
        {linkError && (
          <p id="repo-link-error" className="text-sm text-danger-text">
            {linkError}
          </p>
        )}
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="repo-branch">{REPO_DIALOG_COPY.branchLabel}</Label>
        <Input
          id="repo-branch"
          value={branch}
          onChange={(event) => setBranch(event.target.value)}
          placeholder={REPO_DIALOG_COPY.branchPlaceholder}
          className="font-mono"
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label id="repo-visibility-label">{REPO_DIALOG_COPY.visibilityLabel}</Label>
        <ToggleGroup
          type="single"
          variant="outline"
          value={visibility}
          // Radix reports '' when the pressed item is clicked again; one choice always stays selected.
          onValueChange={(value) => value && setVisibility(value as Visibility)}
          aria-labelledby="repo-visibility-label"
          className="w-full"
        >
          {REPO_VISIBILITY.map((option) => (
            <ToggleGroupItem key={option} value={option} className="h-auto flex-1 flex-col items-start gap-0 px-3 py-2">
              <span>{REPO_DIALOG_COPY.visibility[option].label}</span>
              <span className="text-xs font-normal text-muted-foreground">{REPO_DIALOG_COPY.visibility[option].hint}</span>
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      {isPrivate && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="repo-token">{REPO_DIALOG_COPY.tokenLabel}</Label>
          <Input
            id="repo-token"
            type="password"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            placeholder={REPO_DIALOG_COPY.tokenPlaceholder}
            aria-invalid={Boolean(tokenError)}
            aria-describedby="repo-token-help"
            className="font-mono"
          />
          <p id="repo-token-help" className={tokenError ? 'text-sm text-danger-text' : 'text-xs text-muted-foreground'}>
            {tokenError ?? REPO_DIALOG_COPY.tokenHelper}
          </p>
        </div>
      )}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          {REPO_DIALOG_COPY.cancel}
        </Button>
        <Button type="submit">{REPO_DIALOG_COPY.submit}</Button>
      </DialogFooter>
    </form>
  );
}

/** "Add a repository". */
export function AddRepositoryDialog({ open, onOpenChange, onAdd }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{REPO_DIALOG_COPY.title}</DialogTitle>
          <DialogDescription>{REPO_DIALOG_COPY.description}</DialogDescription>
        </DialogHeader>
        <RepositoryForm
          onAdd={(repository) => {
            onAdd(repository);
            onOpenChange(false);
          }}
          onCancel={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}
