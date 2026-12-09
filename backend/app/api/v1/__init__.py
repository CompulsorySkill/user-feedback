from fastapi import APIRouter

from app.api.v1 import (
    admin_audit,
    admin_boards,
    admin_requirements,
    admin_stats,
    admin_tags,
    admin_uploads,
    admin_users,
    announcements,
    auth,
    boards,
    changelogs,
    dashboard,
    posts,
    roadmap,
    site,
    uploads,
)

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(auth.router)
v1_router.include_router(site.router)
v1_router.include_router(boards.router)
v1_router.include_router(dashboard.router)
v1_router.include_router(admin_boards.router)
v1_router.include_router(admin_tags.router)
v1_router.include_router(admin_audit.router)
v1_router.include_router(admin_stats.router)
v1_router.include_router(admin_uploads.router)
v1_router.include_router(admin_users.router)
v1_router.include_router(admin_requirements.router)
v1_router.include_router(roadmap.router)
v1_router.include_router(posts.router)
v1_router.include_router(changelogs.router)
v1_router.include_router(announcements.router)
v1_router.include_router(uploads.router)

__all__ = ["v1_router"]
