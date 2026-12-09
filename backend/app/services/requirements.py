"""需求项业务规则：状态机、指派 / 认领、关联反馈、公开路线图取数。

事务边界在这层（写操作末尾 commit）；路由只解析参数、调服务、记审计。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal, cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppException
from app.core.identity import AuthenticatedUser, Identity
from app.core.pagination import decode_cursor, encode_cursor
from app.models import Post, Requirement, User
from app.repositories.requirements import RequirementRepository
from app.repositories.uploads import UploadRepository
from app.repositories.users import UserRepository
from app.schemas.common import Page
from app.schemas.enums import (
    PostCategory,
    PostStatus,
    RequirementPriority,
    RequirementStatus,
)
from app.schemas.requirement import (
    AssigneeRef,
    RequirementCreateRequest,
    RequirementDetail,
    RequirementLinkedPost,
    RequirementPostRef,
    RequirementSummary,
    RequirementUpdateRequest,
    RoadmapDetail,
    RoadmapItem,
    RoadmapResponse,
)
from app.services.board_access import identity_role
from app.services.rich_text import validate_rich_text

# 需求项正文里允许的媒体节点 → Upload purpose。
REQUIREMENT_MEDIA_PURPOSES: dict[str, tuple[str, ...]] = {
    "image": ("requirement_image",)
}

# 公开路线图 planned / started 两栏的上限（这两个栏目需要整栏渲染，不做游标）。
ROADMAP_COLUMN_LIMIT = 100
ROADMAP_COMPLETED_LIMIT = 20
# 公开详情页「相关反馈」一页的条数。
RELATED_POSTS_LIMIT = 20

AssigneeScope = Literal["me", "unassigned", "any"]


def member_name(user: User) -> str:
    """指派人的展示名快照：显示名优先，回落到邮箱。"""
    return user.display_name or user.email


def _assignee_refs(assignees: list[Any]) -> list[AssigneeRef]:
    return [
        AssigneeRef(user_id=assignee.user_id, name=assignee.name)
        for assignee in assignees
    ]


def _summary(
    requirement: Requirement,
    *,
    post_count: int,
    assignees: list[Any],
) -> RequirementSummary:
    return RequirementSummary(
        id=requirement.id,
        title=requirement.title,
        status=cast(RequirementStatus, requirement.status),
        priority=cast(RequirementPriority, requirement.priority),
        is_public=requirement.is_public,
        assignees=_assignee_refs(assignees),
        post_count=post_count,
        started_at=requirement.started_at,
        completed_at=requirement.completed_at,
        completed_by_name=requirement.completed_by_name,
        created_at=requirement.created_at,
        updated_at=requirement.updated_at,
    )


def _post_ref(post: Post, slug: str, name: str) -> RequirementPostRef:
    return RequirementPostRef(
        post_id=post.id,
        title=post.title,
        board_slug=slug,
        board_name=name,
        category=cast(PostCategory, post.category),
        status=cast(PostStatus, post.status),
    )


def _public_name(name: str) -> str:
    """公开页只给展示名的安全子集：显示名没填时回落到邮箱，那就只留 @ 前的部分。"""
    local, at, _domain = name.partition("@")
    return local if at else name


def _roadmap_item(
    requirement: Requirement,
    assignee_names: list[str] | None = None,
    assigned_to_me: bool = False,
) -> RoadmapItem:
    return RoadmapItem(
        id=requirement.id,
        title=requirement.title,
        status=cast(RequirementStatus, requirement.status),
        priority=cast(RequirementPriority, requirement.priority),
        assignees=[_public_name(name) for name in assignee_names or []],
        assigned_to_me=assigned_to_me,
        updated_at=requirement.updated_at,
    )


class RequirementService:
    def __init__(
        self,
        session: AsyncSession,
        requirements: RequirementRepository,
        users: UserRepository,
        uploads: UploadRepository,
    ) -> None:
        self.session = session
        self.requirements = requirements
        self.users = users
        self.uploads = uploads

    # ------------------------------------------------------------------ #
    # 读
    # ------------------------------------------------------------------ #

    async def list_page(
        self,
        *,
        limit: int,
        cursor_raw: str | None = None,
        statuses: list[str] | None = None,
        priorities: list[str] | None = None,
        is_public: bool | None = None,
        assignee_scope: AssigneeScope = "any",
        viewer_id: int | None = None,
        assignee_id: int | None = None,
        post_id: uuid.UUID | None = None,
        query: str | None = None,
    ) -> Page[RequirementSummary]:
        cursor = decode_cursor(cursor_raw)
        unassigned = assignee_scope == "unassigned"
        target_assignee: int | None = None
        if assignee_scope == "me":
            target_assignee = viewer_id
        elif assignee_scope == "any":
            target_assignee = assignee_id
        rows = await self.requirements.list_page(
            limit=limit + 1,
            cursor=cursor,
            statuses=statuses,
            priorities=priorities,
            is_public=is_public,
            unassigned=unassigned,
            assignee_id=target_assignee,
            post_id=post_id,
            query=query,
        )
        has_more = len(rows) > limit
        rows = rows[:limit]
        ids = [requirement.id for requirement, _ in rows]
        assignee_map = await self.requirements.assignees_for(ids)
        return Page(
            items=[
                _summary(
                    requirement,
                    post_count=count,
                    assignees=assignee_map.get(requirement.id, []),
                )
                for requirement, count in rows
            ],
            next_cursor=(
                encode_cursor(rows[-1][0].created_at, rows[-1][0].id)
                if has_more and rows
                else None
            ),
        )

    async def detail(self, requirement_id: uuid.UUID) -> RequirementDetail:
        requirement = await self._get_or_404(requirement_id)
        assignee_map = await self.requirements.assignees_for([requirement.id])
        post_map = await self.requirements.posts_for([requirement.id])
        posts = [
            RequirementLinkedPost(
                **_post_ref(post, slug, name).model_dump(),
                created_at=post.created_at,
            )
            for post, slug, name in post_map.get(requirement.id, [])
        ]
        summary = _summary(
            requirement,
            post_count=len(posts),
            assignees=assignee_map.get(requirement.id, []),
        )
        return RequirementDetail(
            **summary.model_dump(),
            content=requirement.content,
            posts=posts,
        )

    async def list_for_post(
        self, post_id: uuid.UUID, *, include_private: bool
    ) -> list[RequirementSummary]:
        """反馈详情页用：相关需求项（非管理员只返回已公开的）。"""
        return [
            _summary(requirement, post_count=0, assignees=[])
            for requirement in await self.requirements.list_for_post(
                post_id, include_private=include_private
            )
        ]

    # ------------------------------------------------------------------ #
    # 写（管理员）
    # ------------------------------------------------------------------ #

    async def create(
        self, payload: RequirementCreateRequest, admin: User
    ) -> RequirementDetail:
        content = await self._validated_content(payload.content, admin)
        requirement = Requirement(
            title=payload.title,
            content=content,
            priority=payload.priority,
            is_public=payload.is_public,
        )
        self.session.add(requirement)
        await self.session.flush()

        await self._set_assignees(requirement, payload.assignee_ids, admin)
        await self._set_posts(requirement, list(payload.post_ids))
        await self.session.commit()
        return await self.detail(requirement.id)

    async def update(
        self, requirement_id: uuid.UUID, payload: RequirementUpdateRequest, admin: User
    ) -> RequirementDetail:
        requirement = await self._get_or_404(requirement_id)
        if payload.title is not None:
            requirement.title = payload.title
        if payload.priority is not None:
            requirement.priority = payload.priority
        if payload.is_public is not None:
            requirement.is_public = payload.is_public
        if payload.content is not None:
            requirement.content = await self._validated_content(payload.content, admin)
        await self.session.commit()
        return await self.detail(requirement.id)

    async def change_status(
        self, requirement_id: uuid.UUID, target: str, admin: User
    ) -> tuple[RequirementDetail, str]:
        """返回 (详情, 变更前状态)，供路由写审计的前后值。"""
        requirement = await self._get_or_404(requirement_id)
        previous = requirement.status
        if previous == target:
            return await self.detail(requirement.id), previous
        if previous == "planned" and target == "completed":
            raise AppException(
                409,
                code="REQUIREMENT_STATUS_INVALID",
                detail="必须先进入进行中，才能标记完成",
            )

        now = datetime.now(UTC)
        if target == "started" and requirement.started_at is None:
            # 只写一次：回退到 planned 再进 started 不覆盖首次开工时间。
            requirement.started_at = now
        if target == "completed":
            requirement.completed_at = now
            requirement.completed_by_id = admin.id
            requirement.completed_by_name = member_name(admin)
        elif previous == "completed":
            requirement.completed_at = None
            requirement.completed_by_id = None
            requirement.completed_by_name = None
        requirement.status = target
        await self.session.commit()
        return await self.detail(requirement.id), previous

    async def set_assignees(
        self, requirement_id: uuid.UUID, user_ids: list[int], admin: User
    ) -> RequirementDetail:
        requirement = await self._get_or_404(requirement_id)
        await self._set_assignees(requirement, user_ids, admin)
        await self.session.commit()
        return await self.detail(requirement.id)

    async def set_posts(
        self, requirement_id: uuid.UUID, post_ids: list[uuid.UUID]
    ) -> RequirementDetail:
        requirement = await self._get_or_404(requirement_id)
        await self._set_posts(requirement, post_ids)
        await self.session.commit()
        return await self.detail(requirement.id)

    async def claim(self, requirement_id: uuid.UUID, admin: User) -> RequirementDetail:
        """认领只能动自己；已完成项不可认领。"""
        requirement = await self._get_or_404(requirement_id)
        if requirement.completed_at is not None:
            raise AppException(
                409,
                code="REQUIREMENT_COMPLETED",
                detail="已完成的需求项不能再认领",
            )
        if admin.id not in await self.requirements.assignee_ids(requirement.id):
            await self.requirements.add_assignee(
                requirement.id, user_id=admin.id, name=member_name(admin)
            )
            await self.session.commit()
        return await self.detail(requirement.id)

    async def unclaim(
        self, requirement_id: uuid.UUID, admin: User
    ) -> RequirementDetail:
        await self._get_or_404(requirement_id)
        await self.requirements.remove_assignee(requirement_id, user_id=admin.id)
        await self.session.commit()
        return await self.detail(requirement_id)

    async def delete(self, requirement_id: uuid.UUID) -> None:
        requirement = await self._get_or_404(requirement_id)
        await self.requirements.delete(requirement)
        await self.session.commit()

    # ------------------------------------------------------------------ #
    # 公开路线图
    # ------------------------------------------------------------------ #

    async def roadmap(
        self,
        *,
        identity: Identity = None,
        completed_cursor_raw: str | None = None,
    ) -> RoadmapResponse:
        planned = await self.requirements.list_public_column(
            status="planned", limit=ROADMAP_COLUMN_LIMIT
        )
        started = await self.requirements.list_public_column(
            status="started", limit=ROADMAP_COLUMN_LIMIT
        )
        cursor = decode_cursor(completed_cursor_raw)
        completed = await self.requirements.list_public_completed(
            limit=ROADMAP_COMPLETED_LIMIT + 1, cursor=cursor
        )
        has_more = len(completed) > ROADMAP_COMPLETED_LIMIT
        completed = completed[:ROADMAP_COMPLETED_LIMIT]
        last = completed[-1] if completed else None
        # 一次批量取三栏的指派人，避免每张卡片各查一次。
        assignee_map = await self.requirements.assignees_for(
            [item.id for item in [*planned, *started, *completed]]
        )
        me = identity.user.id if isinstance(identity, AuthenticatedUser) else None

        def names(requirement: Requirement) -> list[str]:
            return [row.name for row in assignee_map.get(requirement.id, [])]

        def mine(requirement: Requirement) -> bool:
            rows = assignee_map.get(requirement.id, [])
            return me is not None and any(row.user_id == me for row in rows)

        def item(requirement: Requirement) -> RoadmapItem:
            return _roadmap_item(requirement, names(requirement), mine(requirement))

        return RoadmapResponse(
            planned=[item(row) for row in planned],
            started=[item(row) for row in started],
            completed=[item(row) for row in completed],
            completed_next_cursor=(
                encode_cursor(last.completed_at, last.id)
                if has_more and last is not None and last.completed_at is not None
                else None
            ),
        )

    async def public_detail(
        self,
        requirement_id: uuid.UUID,
        *,
        identity: Identity = None,
        related_cursor_raw: str | None = None,
    ) -> RoadmapDetail:
        requirement = await self.requirements.get_public(requirement_id)
        if requirement is None:
            # 未公开与不存在同一个错误码：不确认「这里其实有个东西」。
            raise AppException(404, code="REQUIREMENT_NOT_FOUND", detail="需求项不存在")
        cursor = decode_cursor(related_cursor_raw)
        rows = await self.requirements.linked_posts_visible(
            requirement.id,
            role=identity_role(identity),
            limit=RELATED_POSTS_LIMIT + 1,
            cursor=cursor,
        )
        has_more = len(rows) > RELATED_POSTS_LIMIT
        rows = rows[:RELATED_POSTS_LIMIT]
        last_post = rows[-1][0] if rows else None
        assignee_map = await self.requirements.assignees_for([requirement.id])
        me = identity.user.id if isinstance(identity, AuthenticatedUser) else None
        assignee_rows = assignee_map.get(requirement.id, [])
        return RoadmapDetail(
            **_roadmap_item(
                requirement,
                [row.name for row in assignee_rows],
                me is not None and any(row.user_id == me for row in assignee_rows),
            ).model_dump(),
            content=requirement.content,
            related_posts=[_post_ref(post, slug, name) for post, slug, name in rows],
            related_next_cursor=(
                encode_cursor(last_post.created_at, last_post.id)
                if has_more and last_post is not None
                else None
            ),
        )

    # ------------------------------------------------------------------ #
    # 内部
    # ------------------------------------------------------------------ #

    async def _get_or_404(self, requirement_id: uuid.UUID) -> Requirement:
        requirement = await self.requirements.get(requirement_id)
        if requirement is None:
            raise AppException(404, code="REQUIREMENT_NOT_FOUND", detail="需求项不存在")
        return requirement

    async def _validated_content(
        self, content: dict[str, Any] | None, admin: User
    ) -> dict[str, Any] | None:
        if content is None:
            return None
        await validate_rich_text(
            content,
            identity_keys=[AuthenticatedUser(user=admin).key],
            allowed_purposes=REQUIREMENT_MEDIA_PURPOSES,
            uploads=self.uploads,
        )
        return content

    async def _set_assignees(
        self, requirement: Requirement, user_ids: list[int], admin: User
    ) -> None:
        wanted = sorted(set(user_ids))
        if not wanted:
            await self.requirements.replace_assignees(requirement.id, [])
            return
        allowed = await self.users.list_admin_ids(
            system_admin_emails=settings.admin_email_set
        )
        unknown = [user_id for user_id in wanted if user_id not in allowed]
        if unknown:
            raise AppException(
                422,
                code="ASSIGNEE_NOT_FOUND",
                detail=f"以下账号不是管理员：{', '.join(str(i) for i in unknown)}",
            )
        members: list[tuple[int, str]] = []
        for user_id in wanted:
            user = await self.users.get_by_id(user_id)
            if user is None:
                raise AppException(
                    422,
                    code="ASSIGNEE_NOT_FOUND",
                    detail=f"用户 {user_id} 不存在",
                )
            members.append((user.id, member_name(user)))
        await self.requirements.replace_assignees(requirement.id, members)

    async def _set_posts(
        self, requirement: Requirement, post_ids: list[uuid.UUID]
    ) -> None:
        wanted = sorted(set(post_ids))
        existing = await self.requirements.existing_post_ids(wanted)
        missing = [str(post_id) for post_id in wanted if post_id not in existing]
        if missing:
            raise AppException(
                404,
                code="POST_NOT_FOUND",
                detail=f"反馈不存在：{', '.join(missing)}",
            )
        await self.requirements.replace_posts(requirement.id, wanted)


__all__ = [
    "REQUIREMENT_MEDIA_PURPOSES",
    "RELATED_POSTS_LIMIT",
    "ROADMAP_COLUMN_LIMIT",
    "ROADMAP_COMPLETED_LIMIT",
    "RequirementService",
    "member_name",
]
