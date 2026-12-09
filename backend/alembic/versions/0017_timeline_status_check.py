"""时间线的分类快照加 CHECK 约束

`post_timeline_events.from_status` / `to_status` 是**分类的前后快照**，只应该出现
`backlog / planned / started / completed / not_planned / duplicate` 或 NULL。
0016 之前的旧代码把 status 值（`open` 等）写进了这两列，迁移只在
`status_changed` / `created` 两个事件上做了归一化；任何漏网的行都会让
`GET /v1/posts/{id}` 在响应校验阶段抛 ValidationError（整页 500）。

这里两步走：先把非分类值统一清成 NULL（自愈历史脏数据），再加约束——之后
再有人往这两列写 status 值，会在插入时报 IntegrityError，而不是等到读接口才炸。

Revision ID: 0017_timeline_status_check
Revises: 0016_requirement_items
Create Date: 2026-02-15 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_timeline_status_check"
down_revision: str | None = "0016_requirement_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = (
    "backlog",
    "planned",
    "started",
    "completed",
    "not_planned",
    "duplicate",
)
_IN_LIST = ", ".join(f"'{value}'" for value in CATEGORIES)


def upgrade() -> None:
    # 先清脏值，再创建约束；顺序反了会直接撞约束失败。
    for column in ("from_status", "to_status"):
        op.execute(
            sa.text(
                f"UPDATE post_timeline_events SET {column} = NULL"
                f" WHERE {column} IS NOT NULL AND {column} NOT IN ({_IN_LIST})"
            )
        )

    # 约束名只给列名，命名约定会补成 ck_<table>_<name>（直接写全名会重复前缀）。
    with op.batch_alter_table("post_timeline_events") as batch:
        batch.create_check_constraint(
            "from_status",
            f"from_status IS NULL OR from_status IN ({_IN_LIST})",
        )
        batch.create_check_constraint(
            "to_status",
            f"to_status IS NULL OR to_status IN ({_IN_LIST})",
        )


def downgrade() -> None:
    """只去掉约束。归一化清掉的旧 status 值无法还原（旧值本就写错了列）。"""
    # drop 同样走命名约定，所以这里也传裸列名。
    with op.batch_alter_table("post_timeline_events") as batch:
        batch.drop_constraint("from_status", type_="check")
        batch.drop_constraint("to_status", type_="check")
