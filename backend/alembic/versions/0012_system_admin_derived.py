"""角色模型：系统管理员改由 ADMIN_EMAILS 派生，历史 admin 行归零

旧模型在每次登录时按 ``ADMIN_EMAILS`` 覆写 ``users.role``，于是「谁是管理员」这件事
同时存在于环境变量和数据库里。新模型只有两个来源：

- ``system_admin``：仅 ``ADMIN_EMAILS``，请求时派生，不落库；
- ``admin``：数据库里由系统管理员在界面上授予。

因此本迁移不做结构变更，只把历史上由 env 同步来的 ``admin`` 行重置为 ``user``：
上线后管理员集合恰好等于 ``ADMIN_EMAILS``（即系统管理员），其余管理员由系统管理员
重新授予。这是有意的权限重置，避免「早已从 ADMIN_EMAILS 移除的人永久留任」。

Revision ID: 0012_system_admin_derived
Revises: 0011_post_mentions
Create Date: 2026-11-27 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_system_admin_derived"
down_revision: str | None = "0011_post_mentions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE users SET role = 'user' WHERE role = 'admin'"))


def downgrade() -> None:
    """数据迁移不可逆：原 admin 是谁只存在于当时的 ADMIN_EMAILS，无法还原。"""
    return None
