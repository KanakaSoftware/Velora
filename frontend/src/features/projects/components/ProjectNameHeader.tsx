import { useState, type FormEvent, type KeyboardEvent, type MouseEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { StatusChip } from '@/components/common/StatusChip';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { routes } from '@/routes/paths';
import type { ProjectOut } from '@/types/api';
import { useDeleteProjectMutation, useUpdateProjectMutation } from '../api/projectsApi';
import { PROJECT_COPY, PROJECT_NAME_MAX_LENGTH } from '../constants';
import { DeleteProjectDialog } from './DeleteProjectDialog';

interface Props {
  project: ProjectOut;
}

function keepInputFocus(event: MouseEvent) {
  event.preventDefault();
}

/** The name, its status and the header actions; the name edits in place. */
export function ProjectNameHeader({ project }: Props) {
  const navigate = useNavigate();
  const [updateProject] = useUpdateProjectMutation();
  const [deleteProject, { isLoading: deleting }] = useDeleteProjectMutation();
  const [draft, setDraft] = useState<string | null>(null);
  const [showRequired, setShowRequired] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const editing = draft !== null;

  function confirmDelete() {
    setConfirmingDelete(false);
    deleteProject(project.id)
      .unwrap()
      .then(() => {
        toast.success(PROJECT_COPY.deleted);
        navigate(routes.projects());
      })
      .catch(() => toast.error(PROJECT_COPY.deleteFailed));
  }

  function startEditing() {
    setDraft(project.name);
    setShowRequired(false);
  }

  function save() {
    const name = (draft ?? '').trim();
    if (!name) return setShowRequired(true);
    setDraft(null);
    if (name === project.name) return;
    updateProject({ projectId: project.id, body: { name } })
      .unwrap()
      .catch(() => toast.error(PROJECT_COPY.renameFailed));
  }

  function cancelEditing() {
    setDraft(null);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    save();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') cancelEditing();
  }

  return (
    <div className="flex items-center gap-3">
      <div className="flex min-w-0 flex-1 items-center gap-2.5">
        {editing ? (
          <form onSubmit={handleSubmit} className="w-full max-w-130">
            <div className="flex items-center gap-1.5">
              <Input
                autoFocus
                value={draft}
                maxLength={PROJECT_NAME_MAX_LENGTH}
                aria-label={PROJECT_COPY.nameLabel}
                aria-invalid={showRequired}
                onChange={(event) => setDraft(event.target.value)}
                onBlur={save}
                onKeyDown={handleKeyDown}
                className="h-12 px-2.5 text-3xl font-semibold tracking-tight md:text-3xl"
              />
              {/* Keeping focus in the input stops its blur from saving before a button's click lands. */}
              <Button type="submit" onMouseDown={keepInputFocus}>
                {PROJECT_COPY.save}
              </Button>
              <Button type="button" variant="outline" onMouseDown={keepInputFocus} onClick={cancelEditing}>
                {PROJECT_COPY.cancel}
              </Button>
            </div>
            {showRequired && (
              <p role="alert" className="mt-1 text-sm text-danger-text">
                {PROJECT_COPY.nameRequired}
              </p>
            )}
          </form>
        ) : (
          <h1 className="truncate text-3xl font-semibold tracking-tight" title={project.name}>
            {project.name}
          </h1>
        )}
        <StatusChip status={project.status} />
      </div>
      {!editing && (
        <>
          <Button type="button" variant="outline" onClick={startEditing}>
            {PROJECT_COPY.editName}
          </Button>
          <Button type="button" variant="destructive" disabled={deleting} onClick={() => setConfirmingDelete(true)}>
            {PROJECT_COPY.deleteProject}
          </Button>
        </>
      )}
      <Button asChild>
        <Link to={routes.newRun(project.id)}>{PROJECT_COPY.newRun}</Link>
      </Button>
      <DeleteProjectDialog
        open={confirmingDelete}
        projectName={project.name}
        onConfirm={confirmDelete}
        onCancel={() => setConfirmingDelete(false)}
      />
    </div>
  );
}
