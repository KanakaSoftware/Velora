"""Database access for the projects table."""

import uuid

from sqlalchemy import select
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.models import Project, Run


async def create(db: AsyncSession, user_email: str, name: str, description: str | None) -> Project:
    project = Project(id=str(uuid.uuid4()), user_email=user_email, name=name, description=description)
    db.add(project)
    await db.commit()
    return project


async def get_for_user(db: AsyncSession, project_id: str, user_email: str) -> Project | None:
    """The project, or None if it doesn't exist, belongs to someone else or is deleted."""
    project = await db.get(Project, project_id)
    if project is None or project.user_email != user_email or project.deleted_at is not None:
        return None
    return project


async def list_for_user(db: AsyncSession, user_email: str) -> tuple[list[Project], list[Run]]:
    """The user's non-deleted projects (newest activity first) and all their non-deleted runs."""
    projects = list(await db.scalars(
        select(Project)
        .where(Project.user_email == user_email, Project.deleted_at.is_(None))
        .order_by(Project.updated_at.desc())
    ))
    if not projects:
        return [], []
    runs = list(await db.scalars(
        select(Run).where(Run.project_id.in_([p.id for p in projects]), Run.deleted_at.is_(None))
    ))
    return projects, runs


async def update(db: AsyncSession, project: Project, fields: dict) -> Project:
    for name, value in fields.items():
        setattr(project, name, value)
    await db.commit()
    return project


async def soft_delete(db: AsyncSession, project: Project) -> None:
    project.deleted_at = utcnow()
    await db.commit()


async def touch(db: AsyncSession, project_id: str) -> None:
    """Bump updated_at so the projects list sorts by activity. Committed by the caller."""
    await db.execute(sa_update(Project).where(Project.id == project_id).values(updated_at=utcnow()))
