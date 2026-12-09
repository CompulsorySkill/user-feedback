"""需求项数据访问：读路径带 post_count，写路径只改关联行（不 commit）。

可见性过滤（公开详情页的关联反馈）必须下推到 SQL —— 与看板读路径共用
``board_view_condition``，不能在 Python 里对已分页的结果二次筛。
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, case, delete, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Cursor
from app.models import (
    Board,
    Post,
    PostRequirement,
    Requirement,
    RequirementAssignee,
)
from app.repositories.visibility import board_view_condition

# (需求项, 关联反馈条数)
RequirementRow = tuple[Requirement, int]


def _priority_rank():
    """high → 0、medium → 1、low → 2，公开路线图的排序契约。"""
    return case(
        (Requirement.priority == "high", 0),
        (Requirement.priority == "medium", 1),
        else_=2,
    )


class RequirementRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, requirement_id: uuid.UUID) -> Requirement | None:
        # 用 select 而不是 session.get：commit 之后 ``updated_at``（onupdate）会处于
        # 过期状态，identity map 命中时 get() 不会发 SQL，随后取该字段会炸 MissingGreenlet。
        return await self.session.scalar(
            select(Requirement)
            .where(Requirement.id == requirement_id)
            .execution_options(populate_existing=True)
        )

    async def get_public(self, requirement_id: uuid.UUID) -> Requirement | None:
        return await self.session.scalar(
            select(Requirement).where(
                Requirement.id == requirement_id,
                Requirement.is_public.is_(True),
            )
        )

    def _base(self) -> Select[tuple[Requirement, int]]:
        counts = (
            select(
                PostRequirement.requirement_id.label("requirement_id"),
                func.count(PostRequirement.post_id).label("count"),
            )
            .group_by(PostRequirement.requirement_id)
            .subquery()
        )
        return select(Requirement, func.coalesce(counts.c.count, 0)).outerjoin(
            counts, counts.c.requirement_id == Requirement.id
        )

    async def list_page(
        self,
        *,
        limit: int,
        cursor: Cursor | None = None,
        statuses: Sequence[str] | None = None,
        priorities: Sequence[str] | None = None,
        is_public: bool | None = None,
        unassigned: bool = False,
        assignee_id: int | None = None,
        post_id: uuid.UUID | None = None,
        query: str | None = None,
    ) -> list[RequirementRow]:
        stmt = self._base()
        if statuses:
            stmt = stmt.where(Requirement.status.in_(list(statuses)))
        if priorities:
            stmt = stmt.where(Requirement.priority.in_(list(priorities)))
        if is_public is not None:
            stmt = stmt.where(Requirement.is_public.is_(is_public))
        if unassigned:
            assigned = (
                select(RequirementAssignee.requirement_id)
                .where(RequirementAssignee.requirement_id == Requirement.id)
                .correlate(Requirement)
                .exists()
            )
            stmt = stmt.where(~assigned)
        elif assignee_id is not None:
            assigned_to = (
                select(RequirementAssignee.requirement_id)
                .where(
                    RequirementAssignee.requirement_id == Requirement.id,
                    RequirementAssignee.user_id == assignee_id,
                )
                .correlate(Requirement)
                .exists()
            )
            stmt = stmt.where(assigned_to)
        if post_id is not None:
            linked = (
                select(PostRequirement.requirement_id)
                .where(
                    PostRequirement.requirement_id == Requirement.id,
                    PostRequirement.post_id == post_id,
                )
                .correlate(Requirement)
                .exists()
            )
            stmt = stmt.where(linked)
        if query:
            escaped = (
                query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            stmt = stmt.where(Requirement.title.ilike(f"%{escaped}%", escape="\\"))
        if cursor is not None:
            stmt = stmt.where(
                tuple_(Requirement.created_at, Requirement.id)
                < tuple_(cursor.created_at, cursor.id)
            )
        stmt = stmt.order_by(Requirement.created_at.desc(), Requirement.id.desc())
        rows = await self.session.execute(stmt.limit(limit))
        return [(requirement, int(count)) for requirement, count in rows.all()]

    async def list_public_column(self, *, status: str, limit: int) -> list[Requirement]:
        """planned / started 两栏：priority 高→低，再按创建时间倒序（不分页）。"""
        rows = await self.session.execute(
            select(Requirement)
            .where(Requirement.is_public.is_(True), Requirement.status == status)
            .order_by(
                _priority_rank(),
                Requirement.created_at.desc(),
                Requirement.id.desc(),
            )
            .limit(limit)
        )
        return list(rows.scalars().all())

    async def list_public_completed(
        self, *, limit: int, cursor: Cursor | None = None
    ) -> list[Requirement]:
        """已完成项：按完成时间倒序 keyset 分页（completed_at 恒非空）。"""
        stmt = select(Requirement).where(
            Requirement.is_public.is_(True),
            Requirement.status == "completed",
        )
        if cursor is not None:
            stmt = stmt.where(
                tuple_(Requirement.completed_at, Requirement.id)
                < tuple_(cursor.created_at, cursor.id)
            )
        stmt = stmt.order_by(
            Requirement.completed_at.desc(), Requirement.id.desc()
        ).limit(limit)
        rows = await self.session.execute(stmt)
        return list(rows.scalars().all())

    async def assignees_for(
        self, requirement_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[RequirementAssignee]]:
        if not requirement_ids:
            return {}
        rows = await self.session.execute(
            select(RequirementAssignee)
            .where(RequirementAssignee.requirement_id.in_(list(requirement_ids)))
            .order_by(
                RequirementAssignee.created_at.asc(), RequirementAssignee.user_id.asc()
            )
        )
        result: dict[uuid.UUID, list[RequirementAssignee]] = {}
        for assignee in rows.scalars():
            result.setdefault(assignee.requirement_id, []).append(assignee)
        return result

    async def posts_for(
        self, requirement_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, list[tuple[Post, str, str]]]:
        if not requirement_ids:
            return {}
        rows = await self.session.execute(
            select(PostRequirement.requirement_id, Post, Board.slug, Board.name)
            .join(Post, Post.id == PostRequirement.post_id)
            .join(Board, Board.id == Post.board_id)
            .where(PostRequirement.requirement_id.in_(list(requirement_ids)))
            .order_by(Post.created_at.desc(), Post.id.desc())
        )
        result: dict[uuid.UUID, list[tuple[Post, str, str]]] = {}
        for requirement_id, post, slug, name in rows.all():
            result.setdefault(requirement_id, []).append((post, slug, name))
        return result

    async def linked_posts_visible(
        self,
        requirement_id: uuid.UUID,
        *,
        role: str | None,
        limit: int,
        cursor: Cursor | None = None,
    ) -> list[tuple[Post, str, str]]:
        """公开详情页的关联反馈：按当前身份可见的看板过滤（SQL 侧）。"""
        stmt = (
            select(Post, Board.slug, Board.name)
            .join(PostRequirement, PostRequirement.post_id == Post.id)
            .join(Board, Board.id == Post.board_id)
            .where(PostRequirement.requirement_id == requirement_id)
            .order_by(Post.created_at.desc(), Post.id.desc())
        )
        condition = board_view_condition(role)
        if condition is not None:
            stmt = stmt.where(condition)
        if cursor is not None:
            stmt = stmt.where(
                tuple_(Post.created_at, Post.id) < tuple_(cursor.created_at, cursor.id)
            )
        rows = await self.session.execute(stmt.limit(limit))
        return [(post, slug, name) for post, slug, name in rows.all()]

    async def list_for_post(
        self, post_id: uuid.UUID, *, include_private: bool
    ) -> list[Requirement]:
        stmt = (
            select(Requirement)
            .join(PostRequirement, PostRequirement.requirement_id == Requirement.id)
            .where(PostRequirement.post_id == post_id)
            .order_by(Requirement.created_at.asc(), Requirement.id.asc())
        )
        if not include_private:
            stmt = stmt.where(Requirement.is_public.is_(True))
        rows = await self.session.execute(stmt)
        return list(rows.scalars().all())

    async def post_ids(self, requirement_id: uuid.UUID) -> set[uuid.UUID]:
        rows = await self.session.execute(
            select(PostRequirement.post_id).where(
                PostRequirement.requirement_id == requirement_id
            )
        )
        return set(rows.scalars())

    async def assignee_ids(self, requirement_id: uuid.UUID) -> set[int]:
        rows = await self.session.execute(
            select(RequirementAssignee.user_id).where(
                RequirementAssignee.requirement_id == requirement_id
            )
        )
        return set(rows.scalars())

    async def existing_post_ids(self, post_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
        if not post_ids:
            return set()
        rows = await self.session.execute(
            select(Post.id).where(Post.id.in_(list(post_ids)))
        )
        return set(rows.scalars())

    async def replace_posts(
        self, requirement_id: uuid.UUID, post_ids: Sequence[uuid.UUID]
    ) -> None:
        await self.session.execute(
            delete(PostRequirement).where(
                PostRequirement.requirement_id == requirement_id
            )
        )
        self.session.add_all(
            PostRequirement(requirement_id=requirement_id, post_id=post_id)
            for post_id in sorted(set(post_ids))
        )

    async def replace_assignees(
        self, requirement_id: uuid.UUID, members: Sequence[tuple[int, str]]
    ) -> None:
        await self.session.execute(
            delete(RequirementAssignee).where(
                RequirementAssignee.requirement_id == requirement_id
            )
        )
        self.session.add_all(
            RequirementAssignee(
                requirement_id=requirement_id, user_id=user_id, name=name
            )
            for user_id, name in members
        )

    async def add_assignee(
        self, requirement_id: uuid.UUID, *, user_id: int, name: str
    ) -> None:
        self.session.add(
            RequirementAssignee(
                requirement_id=requirement_id, user_id=user_id, name=name
            )
        )

    async def remove_assignee(self, requirement_id: uuid.UUID, *, user_id: int) -> None:
        await self.session.execute(
            delete(RequirementAssignee).where(
                RequirementAssignee.requirement_id == requirement_id,
                RequirementAssignee.user_id == user_id,
            )
        )

    async def delete(self, requirement: Requirement) -> None:
        await self.session.delete(requirement)
