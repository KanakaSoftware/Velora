"""Project endpoints: CRUD, the projects overview, and the runs of a project."""

from datetime import date

from fastapi import APIRouter, status

from app.api.deps import CurrentUserEmailDep, DbDep, OwnedProjectDep, RunSettingsDep
from app.api.v1.endpoints.runs import build_run_out, build_run_outs
from app.core.constants import APP_NAME
from app.core.logging_config import get_logger
from app.db.models import Project, Run
from app.repositories import projects, run_documents, runs, tasks
from app.repositories.tasks import TaskCounts
from app.schemas.projects import ProjectCreate, ProjectListOut, ProjectOut, ProjectUpdate
from app.schemas.runs import RunListOut, RunOut
from app.services import run_summary, workflow_service

logger = get_logger(__name__)

router = APIRouter()


def _project_out(
    project: Project,
    project_runs: list[Run],
    max_versions: dict[str, int],
    today: date,
    task_counts: dict[str, TaskCounts] | None = None,
) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        name=project.name,
        description=project.description,
        status=run_summary.project_status(project_runs),
        run_count=len(project_runs),
        latest_run=run_summary.latest_run(project_runs, max_versions, today, task_counts),
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


async def _single_project_out(db: DbDep, project: Project) -> ProjectOut:
    project_runs = await runs.list_for_project(db, project.id)
    max_versions = await run_documents.max_version_by_run(db, [r.session_id for r in project_runs])
    task_counts = await tasks.counts(db, project_runs)
    return _project_out(project, project_runs, max_versions, run_summary.today_utc(), task_counts)


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(body: ProjectCreate, user_email: CurrentUserEmailDep, db: DbDep):
    project = await projects.create(db, user_email, body.name, body.description)
    logger.info("projects.created", project_id=project.id)
    return _project_out(project, [], {}, run_summary.today_utc())


@router.get("", response_model=ProjectListOut)
async def list_projects(user_email: CurrentUserEmailDep, db: DbDep):
    """The caller's projects with status, latest run and needs-attention cards, in a fixed number of queries."""
    all_projects, all_runs = await projects.list_for_user(db, user_email)
    max_versions = await run_documents.max_version_by_run(db, [r.session_id for r in all_runs])
    task_counts = await tasks.counts(db, all_runs)
    today = run_summary.today_utc()
    runs_by_project: dict[str, list[Run]] = {p.id: [] for p in all_projects}
    for run in all_runs:
        runs_by_project[run.project_id].append(run)
    return ProjectListOut(
        projects=[_project_out(p, runs_by_project[p.id], max_versions, today, task_counts) for p in all_projects],
        needs_attention=run_summary.needs_attention(all_projects, all_runs),
    )


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(project: OwnedProjectDep, db: DbDep):
    return await _single_project_out(db, project)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(body: ProjectUpdate, project: OwnedProjectDep, db: DbDep):
    await projects.update(db, project, body.model_dump(include=body.model_fields_set))
    return await _single_project_out(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project: OwnedProjectDep, db: DbDep):
    """Soft delete. Background tasks of its runs finish; their results stay hidden."""
    await projects.soft_delete(db, project)
    logger.info("projects.deleted", project_id=project.id)


@router.get("/{project_id}/runs", response_model=RunListOut)
async def list_project_runs(project: OwnedProjectDep, db: DbDep):
    project_runs = await runs.list_for_project(db, project.id)
    return RunListOut(runs=await build_run_outs(db, project_runs))


@router.post(
    "/{project_id}/runs", response_model=RunOut, status_code=status.HTTP_201_CREATED, dependencies=[RunSettingsDep]
)
async def create_run(project: OwnedProjectDep, db: DbDep):
    """An empty run in `created`; the dates, note and sources come with the first message."""
    run = await runs.create_in_project(db, project.id, project.user_email)
    try:
        await workflow_service.get_runner().session_service.create_session(
            app_name=APP_NAME, user_id=project.user_email, session_id=run.session_id, state={}
        )
    except Exception:
        await runs.soft_delete(db, run)  # a run without an ADK session can't be used
        raise
    await projects.touch(db, project.id)
    await db.commit()
    logger.info("runs.created", project_id=project.id, run_id=run.session_id, run_number=run.run_number)
    return build_run_out(run, None, run_summary.today_utc())
