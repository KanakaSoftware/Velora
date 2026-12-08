from fastapi import APIRouter, Depends

from app.api.deps import require_database
from app.api.v1.endpoints import agents, auth, health, projects, runs, settings, tasks

router = APIRouter(prefix="/v1")

# These answer 503 while the caller's database is missing or down; health, setup and settings still work.
_needs_database = [Depends(require_database)]

router.include_router(health.router, tags=["health"])
router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(settings.setup_router, prefix="/setup", tags=["settings"])
router.include_router(settings.router, prefix="/settings", tags=["settings"])
router.include_router(agents.router, prefix="/agents", tags=["agents"], dependencies=_needs_database)
router.include_router(projects.router, prefix="/projects", tags=["projects"], dependencies=_needs_database)
router.include_router(runs.router, prefix="/runs", tags=["runs"], dependencies=_needs_database)
router.include_router(tasks.run_router, prefix="/runs", tags=["tasks"], dependencies=_needs_database)
router.include_router(tasks.task_router, prefix="/tasks", tags=["tasks"], dependencies=_needs_database)
