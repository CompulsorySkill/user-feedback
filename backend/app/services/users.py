"""用户目录：只读列表。角色 = 数据库 user/admin 与 ADMIN_EMAILS 派生的系统管理员。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppException
from app.core.roles import ROLE_SYSTEM_ADMIN, StoredRole
from app.models import User
from app.repositories.users import UserRepository, UserRow
from app.schemas.common import Page
from app.schemas.site import AdminMention
from app.schemas.user import AdminUserItem


def _item(row: UserRow) -> AdminUserItem:
    user, post_count, comment_count = row
    is_system_admin = settings.is_system_admin_email(user.email)
    return AdminUserItem(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=ROLE_SYSTEM_ADMIN if is_system_admin else user.role,
        is_system_admin=is_system_admin,
        sso_provider=user.sso_provider,
        post_count=post_count,
        comment_count=comment_count,
        created_at=user.created_at,
    )


class UserService:
    def __init__(self, session: AsyncSession, users: UserRepository) -> None:
        self.session = session
        self.users = users

    async def list_admin_mentions(self) -> list[AdminMention]:
        """公开接口：只需 id 与名字，绝不返回邮箱。"""
        admins = await self.users.list_admins(
            system_admin_emails=settings.admin_email_set
        )
        return [
            AdminMention(id=user.id, name=user.display_name or "管理员")
            for user in admins
        ]

    async def list_page(
        self,
        *,
        limit: int,
        before_id: int | None = None,
        query: str | None = None,
        role: str | None = None,
    ) -> Page[AdminUserItem]:
        emails = settings.admin_email_set
        rows = await self.users.list_page(
            limit=limit + 1,
            system_admin_emails=emails,
            before_id=before_id,
            query=query,
            role=role,
        )
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = str(rows[-1][0].id) if has_more and rows else None
        return Page(items=[_item(row) for row in rows], next_cursor=next_cursor)

    async def set_role(
        self, user_id: int, role: StoredRole
    ) -> tuple[AdminUserItem, str]:
        """提升 / 降级管理员，返回（更新后的用户项，旧的有效存储角色）。

        系统管理员由 ADMIN_EMAILS 指定，不能被界面改写；对它的任何变更请求都拒绕，
        避免出现「界面降级了但仍然具备管理员能力」的错觉。
        """
        user: User | None = await self.users.get_by_id(user_id)
        if user is None:
            raise AppException(404, code="USER_NOT_FOUND", detail="用户不存在")
        if settings.is_system_admin_email(user.email):
            raise AppException(
                409,
                code="CANNOT_CHANGE_SYSTEM_ADMIN",
                detail="系统管理员由 ADMIN_EMAILS 指定，界面不可更改",
            )

        previous = user.role
        user.role = role
        await self.session.commit()

        row = await self.users.get_row(user_id)
        if row is None:  # 理论上不可达：刚提交的事务里必然存在
            raise AppException(404, code="USER_NOT_FOUND", detail="用户不存在")
        return _item(row), previous
