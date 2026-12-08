import { useState, type KeyboardEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { START_COPY, PROJECT_NAME_MAX_LENGTH } from '../constants';

interface Props {
  name: string;
  canRename: boolean;
  onRename: (name: string) => void;
}

/** The started project's name, renamed in place with Enter or on leaving the field. */
export function ProjectNameField({ name, canRename, onRename }: Props) {
  const [draft, setDraft] = useState(name);
  const [renaming, setRenaming] = useState(false);

  function stopEditing() {
    setDraft(name);
    setRenaming(false);
  }

  function commit() {
    const trimmed = draft.trim();
    if (!trimmed || trimmed === name) return stopEditing();
    setRenaming(false);
    onRename(trimmed);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') return commit();
    if (event.key === 'Escape') stopEditing();
  }

  if (renaming) {
    return (
      <Input
        autoFocus
        value={draft}
        maxLength={PROJECT_NAME_MAX_LENGTH}
        placeholder={START_COPY.namePlaceholder}
        aria-label={START_COPY.namePlaceholder}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={handleKeyDown}
        className="h-11.5 border-0 px-2 text-3xl font-semibold tracking-tight shadow-none ring-1.5 ring-primary md:text-3xl"
      />
    );
  }

  return (
    <div className="flex h-11.5 items-baseline gap-3 px-2">
      <h1 className="truncate text-3xl font-semibold tracking-tight" title={name}>
        {name}
      </h1>
      {canRename && (
        <Button
          type="button"
          variant="link"
          size="sm"
          onClick={() => {
            setDraft(name);
            setRenaming(true);
          }}
        >
          {START_COPY.rename}
        </Button>
      )}
    </div>
  );
}
