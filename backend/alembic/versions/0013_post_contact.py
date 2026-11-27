"""反馈新增可选的联系方式，仅作者本人与管理员可见

匿名发布时最常见的诉求是「留个联系方式，但别让所有人看见」。字段因此单独成列，
且**永不进入列表接口**：详情接口只在查看者是作者（含匿名 cookie 持有者）或管理员时
才返回它。允许为空，也允许作者事后修改或清空。

Revision ID: 0013_post_contact
Revises: 0012_system_admin_derived
Create Date: 2026-11-27 14:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_post_contact"
down_revision: str | None = "0012_system_admin_derived"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("contact", sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column("posts", "contact")
