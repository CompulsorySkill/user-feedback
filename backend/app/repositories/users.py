"""用户目录数据访问：id 倒序 keyset 分页，附带反馈 / 评论计数。

``system_admin_emails`` 由服务层从 ``ADMIN_EMAILS`` 传入：系统管理员不落库，
筛选与管理员提及名单都要把它和数据库角色合并。
"""

from __future__ import annotations

from sqlalchemy import Select, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.roles import ROLE_ADMIN, ROLE_SYSTEM_ADMIN, ROLE_USER
from app.models import Comment, Post, User

UserRow = tuple[User, int, int]


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base(self) -> Select[tuple[User, int, int]]:
        post_counts = (
            select(Post.author_id, func.count(Post.id).label("count"))
            .where(Post.author_id.is_not(None))
            .group_by(Post.author_id)
            .subquery()
        )
        comment_counts = (
            select(Comment.author_id, func.count(Comment.id).label("count"))
            .where(Comment.author_id.is_not(None))
            .group_by(Comment.author_id)
            .subquery()
        )
        return (
            select(
                User,
                func.coalesce(post_counts.c.count, 0),
                func.coalesce(comment_counts.c.count, 0),
            )
            .outerjoin(post_counts, post_counts.c.author_id == User.id)
            .outerjoin(comment_counts, comment_counts.c.author_id == User.id)
        )

    @staticmethod
    def _email_in(emails: set[str]):
        """邮箱命中系统管理员名单；空名单时恒为假（不能退化成 IN ()）。"""
        if not emails:
            return false()
        return func.lower(User.email).in_(sorted(emails))

    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_row(self, user_id: int) -> UserRow | None:
        """单个用户 + 反馈 / 评论计数，用于写操作后回行。"""
        result = await self.session.execute(self._base().where(User.id == user_id))
        row = result.first()
        if row is None:
            return None
        user, posts, comments = row
        return (user, int(posts), int(comments))

    async def list_admins(
        self, *, system_admin_emails: set[str], limit: int = 100
    ) -> list[User]:
        """可 @ 提及的管理员：数据库 admin 与 env 系统管理员的并集。"""
        rows = await self.session.execute(
            select(User)
            .where(
                or_(
                    User.role == ROLE_ADMIN,
                    self._email_in(system_admin_emails),
                )
            )
            .order_by(User.id)
            .limit(limit)
        )
        return list(rows.scalars())

    async def list_admin_ids(self, *, system_admin_emails: set[str]) -> set[int]:
        rows = await self.session.execute(
            select(User.id).where(
                or_(
                    User.role == ROLE_ADMIN,
                    self._email_in(system_admin_emails),
                )
            )
        )
        return set(rows.scalars())

    def _apply_role(
        self, stmt: Select[tuple[User, int, int]], role: str, emails: set[str]
    ) -> Select[tuple[User, int, int]]:
        """按有效角色筛选：env 命中的行只算 system_admin，不再算 admin / user。"""
        if role == ROLE_SYSTEM_ADMIN:
            return stmt.where(self._email_in(emails))
        if role == ROLE_ADMIN:
            return stmt.where(User.role == ROLE_ADMIN).where(~self._email_in(emails))
        if role == ROLE_USER:
            return stmt.where(User.role == ROLE_USER).where(~self._email_in(emails))
        return stmt

    async def list_page(
        self,
        *,
        limit: int,
        system_admin_emails: set[str],
        before_id: int | None = None,
        query: str | None = None,
        role: str | None = None,
    ) -> list[UserRow]:
        stmt = self._base().order_by(User.id.desc())
        if before_id is not None:
            stmt = stmt.where(User.id < before_id)
        if role is not None:
            stmt = self._apply_role(stmt, role, system_admin_emails)
        if query:
            escaped = (
                query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            stmt = stmt.where(
                or_(
                    User.email.ilike(pattern, escape="\\"),
                    User.display_name.ilike(pattern, escape="\\"),
                )
            )
        rows = await self.session.execute(stmt.limit(limit))
        return [
            (user, int(posts), int(comments)) for user, posts, comments in rows.all()
        ]
