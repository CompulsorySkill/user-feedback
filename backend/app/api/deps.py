"""API 依赖注入：Repository / Service / Storage / 身份在此装配。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppException
from app.core.identity import (
    AuthenticatedUser,
    Identity,
    ensure_anonymous_identity,
    get_anonymous_identity,
)
from app.core.security import ACCESS_COOKIE, decode_session_token
from app.core.storage import S3Storage, get_storage
from app.models import User
from app.repositories.announcements import AnnouncementRepository
from app.repositories.audit import AuditRepository
from app.repositories.boards import BoardRepository
from app.repositories.changelogs import ChangelogRepository
from app.repositories.comments import CommentRepository
from app.repositories.post_mentions import PostMentionRepository
from app.repositories.post_timeline import PostTimelineRepository
from app.repositories.posts import PostRepository
from app.repositories.requirements import RequirementRepository
from app.repositories.stats import StatsRepository
from app.repositories.tags import TagRepository
from app.repositories.uploads import UploadRepository
from app.repositories.users import UserRepository
from app.repositories.votes import VoteRepository
from app.services.announcements import AnnouncementService
from app.services.audit import AuditService
from app.services.boards import BoardService
from app.services.changelogs import ChangelogService
from app.services.comments import CommentService
from app.services.dashboard import DashboardService
from app.services.mentions import MentionService
from app.services.posts import PostService
from app.services.requirements import RequirementService
from app.services.stats import StatsService
from app.services.tags import TagService
from app.services.upload_cleanup import UploadCleanupService
from app.services.uploads import UploadService
from app.services.users import UserService
from app.services.votes import VoteService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_board_repository(session: SessionDep) -> BoardRepository:
    return BoardRepository(session)


def get_post_repository(session: SessionDep) -> PostRepository:
    return PostRepository(session)


def get_changelog_repository(session: SessionDep) -> ChangelogRepository:
    return ChangelogRepository(session)


def get_announcement_repository(session: SessionDep) -> AnnouncementRepository:
    return AnnouncementRepository(session)


def get_upload_repository(session: SessionDep) -> UploadRepository:
    return UploadRepository(session)


def get_vote_repository(session: SessionDep) -> VoteRepository:
    return VoteRepository(session)


def get_comment_repository(session: SessionDep) -> CommentRepository:
    return CommentRepository(session)


def get_post_timeline_repository(session: SessionDep) -> PostTimelineRepository:
    return PostTimelineRepository(session)


def get_post_mention_repository(session: SessionDep) -> PostMentionRepository:
    return PostMentionRepository(session)


def get_requirement_repository(session: SessionDep) -> RequirementRepository:
    return RequirementRepository(session)


def get_tag_repository(session: SessionDep) -> TagRepository:
    return TagRepository(session)


def get_audit_repository(session: SessionDep) -> AuditRepository:
    return AuditRepository(session)


def get_user_repository(session: SessionDep) -> UserRepository:
    return UserRepository(session)


BoardRepoDep = Annotated[BoardRepository, Depends(get_board_repository)]
PostRepoDep = Annotated[PostRepository, Depends(get_post_repository)]
ChangelogRepoDep = Annotated[ChangelogRepository, Depends(get_changelog_repository)]
AnnouncementRepoDep = Annotated[
    AnnouncementRepository, Depends(get_announcement_repository)
]
UploadRepoDep = Annotated[UploadRepository, Depends(get_upload_repository)]
VoteRepoDep = Annotated[VoteRepository, Depends(get_vote_repository)]
CommentRepoDep = Annotated[CommentRepository, Depends(get_comment_repository)]
PostTimelineRepoDep = Annotated[
    PostTimelineRepository, Depends(get_post_timeline_repository)
]
PostMentionRepoDep = Annotated[
    PostMentionRepository, Depends(get_post_mention_repository)
]
RequirementRepoDep = Annotated[
    RequirementRepository, Depends(get_requirement_repository)
]
TagRepoDep = Annotated[TagRepository, Depends(get_tag_repository)]
AuditRepoDep = Annotated[AuditRepository, Depends(get_audit_repository)]
UserRepoDep = Annotated[UserRepository, Depends(get_user_repository)]


def get_storage_backend() -> S3Storage:
    return get_storage()


StorageDep = Annotated[S3Storage, Depends(get_storage_backend)]


# --------------------------------------------------------------------------- #
# 身份
# --------------------------------------------------------------------------- #


async def get_current_identity(request: Request, session: SessionDep) -> Identity:
    """优先识别 access cookie，其次匿名 cookie，最后为 None。"""
    access = request.cookies.get(ACCESS_COOKIE)
    if access:
        try:
            payload = decode_session_token(access, expected_type="access")
        except AppException:
            payload = None
        if payload is not None:
            user = await session.get(User, int(payload["sub"]))
            if user is not None:
                return AuthenticatedUser(user=user)
    return get_anonymous_identity(request)


IdentityDep = Annotated[Identity, Depends(get_current_identity)]


async def require_admin(identity: IdentityDep) -> User:
    if not isinstance(identity, AuthenticatedUser) or not identity.is_admin:
        raise AppException(403, code="ADMIN_REQUIRED", detail="需要管理员权限")
    return identity.user


AdminUserDep = Annotated[User, Depends(require_admin)]


async def require_system_admin(identity: IdentityDep) -> User:
    """角色管理专用：只有 ADMIN_EMAILS 派生的系统管理员能提升 / 降级管理员。"""
    if not isinstance(identity, AuthenticatedUser):
        raise AppException(403, code="ADMIN_REQUIRED", detail="需要管理员权限")
    if not identity.is_system_admin:
        raise AppException(
            403, code="SYSTEM_ADMIN_REQUIRED", detail="需要系统管理员权限"
        )
    return identity.user


SystemAdminUserDep = Annotated[User, Depends(require_system_admin)]


def resolve_write_identity(
    identity: Identity, request: Request, response: Response
) -> Identity:
    """写操作：登录用户直接用会话身份，否则签发/复用匿名 cookie。"""
    if identity is not None:
        return identity
    return ensure_anonymous_identity(request, response)


# --------------------------------------------------------------------------- #
# 服务装配
# --------------------------------------------------------------------------- #


def get_board_service(session: SessionDep, boards: BoardRepoDep) -> BoardService:
    return BoardService(session, boards)


def get_stats_repository(session: SessionDep) -> StatsRepository:
    return StatsRepository(session)


StatsRepoDep = Annotated[StatsRepository, Depends(get_stats_repository)]


def get_stats_service(session: SessionDep, stats: StatsRepoDep) -> StatsService:
    return StatsService(session, stats)


StatsServiceDep = Annotated[StatsService, Depends(get_stats_service)]


def get_dashboard_service(
    session: SessionDep,
    posts: PostServiceDep,
    announcements: AnnouncementServiceDep,
    changelogs: ChangelogServiceDep,
) -> DashboardService:
    return DashboardService(session, posts, announcements, changelogs)


def get_mention_service(
    mentions: PostMentionRepoDep, comments: CommentRepoDep
) -> MentionService:
    return MentionService(mentions, comments)


def get_post_service(
    session: SessionDep,
    posts: PostRepoDep,
    boards: BoardRepoDep,
    uploads: UploadRepoDep,
    tags: TagRepoDep,
    timeline: PostTimelineRepoDep,
    comments: CommentRepoDep,
    users: UserRepoDep,
    mentions: MentionServiceDep,
    requirements: RequirementServiceDep,
) -> PostService:
    return PostService(
        session,
        posts,
        boards,
        uploads,
        tags,
        timeline,
        comments,
        users,
        mentions,
        requirements,
    )


def get_tag_service(session: SessionDep, tags: TagRepoDep) -> TagService:
    return TagService(session, tags)


def get_audit_service(session: SessionDep, audit: AuditRepoDep) -> AuditService:
    return AuditService(session, audit)


def get_user_service(session: SessionDep, users: UserRepoDep) -> UserService:
    return UserService(session, users)


def get_changelog_service(
    session: SessionDep,
    changelogs: ChangelogRepoDep,
    uploads: UploadRepoDep,
) -> ChangelogService:
    return ChangelogService(session, changelogs, uploads)


def get_announcement_service(
    session: SessionDep,
    announcements: AnnouncementRepoDep,
    uploads: UploadRepoDep,
) -> AnnouncementService:
    return AnnouncementService(session, announcements, uploads)


def get_upload_service(session: SessionDep, storage: StorageDep) -> UploadService:
    return UploadService(session, storage)


def get_upload_cleanup_service(
    session: SessionDep, storage: StorageDep
) -> UploadCleanupService:
    return UploadCleanupService(session, storage)


def get_vote_service(
    session: SessionDep, posts: PostRepoDep, votes: VoteRepoDep
) -> VoteService:
    return VoteService(session, posts, votes)


def get_comment_service(
    session: SessionDep,
    posts: PostRepoDep,
    comments: CommentRepoDep,
    uploads: UploadRepoDep,
    mentions: MentionServiceDep,
) -> CommentService:
    return CommentService(session, posts, comments, uploads, mentions)


def get_requirement_service(
    session: SessionDep,
    requirements: RequirementRepoDep,
    users: UserRepoDep,
    uploads: UploadRepoDep,
) -> RequirementService:
    return RequirementService(session, requirements, users, uploads)


BoardServiceDep = Annotated[BoardService, Depends(get_board_service)]
PostServiceDep = Annotated[PostService, Depends(get_post_service)]
TagServiceDep = Annotated[TagService, Depends(get_tag_service)]
AuditServiceDep = Annotated[AuditService, Depends(get_audit_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ChangelogServiceDep = Annotated[ChangelogService, Depends(get_changelog_service)]
AnnouncementServiceDep = Annotated[
    AnnouncementService, Depends(get_announcement_service)
]
UploadServiceDep = Annotated[UploadService, Depends(get_upload_service)]
UploadCleanupServiceDep = Annotated[
    UploadCleanupService, Depends(get_upload_cleanup_service)
]
VoteServiceDep = Annotated[VoteService, Depends(get_vote_service)]
CommentServiceDep = Annotated[CommentService, Depends(get_comment_service)]
DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
MentionServiceDep = Annotated[MentionService, Depends(get_mention_service)]
RequirementServiceDep = Annotated[RequirementService, Depends(get_requirement_service)]
