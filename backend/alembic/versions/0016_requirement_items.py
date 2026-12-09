"""需求项（requirements）与反馈分类（posts.category）

把任务单位从「反馈」换成「需求项」：

- 新表 `requirements` / `post_requirements` / `requirement_assignees`；
- `posts` 加 `category` / `closed_at` / `closed_by_id`，`status` 收窄为 `open` / `closed`；
- 旧 `post_tasks` 逐行回填成需求项（`is_public=false`）并关联回原反馈，然后 drop 整张表；
- 时间线事件收敛为 `created / edited / category_changed / closed_by_author / reopened`，
  历史 `task_accepted` / `task_completed` 改写成 `category_changed`（忠实地表示当时的
  「进入进行中」「进入已完成」），原始动作名只留在审计日志里。

映射（`downgrade()` 只能近似还原，见各自的 docstring）：

| 旧 status      | 新 status | category      |
| -------------- | --------- | ------------- |
| open           | open      | NULL          |
| planned        | open      | planned       |
| in_progress    | open      | started       |
| completed      | closed    | completed     |
| closed         | closed    | not_planned   |

Revision ID: 0016_requirement_items
Revises: 0015_board_permissions_two_keys
Create Date: 2026-02-14 10:00:00.000000
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "0016_requirement_items"
down_revision: str | None = "0015_board_permissions_two_keys"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FORWARD_CATEGORY = (
    "CASE {col}"
    " WHEN 'planned' THEN 'planned'"
    " WHEN 'in_progress' THEN 'started'"
    " WHEN 'completed' THEN 'completed'"
    " WHEN 'closed' THEN 'not_planned'"
    " ELSE NULL END"
)
FORWARD_EVENT_VALUE = (
    "CASE {col}"
    " WHEN 'open' THEN NULL"
    " WHEN 'planned' THEN 'planned'"
    " WHEN 'in_progress' THEN 'started'"
    " WHEN 'completed' THEN 'completed'"
    " WHEN 'closed' THEN 'not_planned'"
    " ELSE {col} END"
)
BACKWARD_CATEGORY = (
    "CASE {col}"
    " WHEN 'planned' THEN 'planned'"
    " WHEN 'started' THEN 'in_progress'"
    " WHEN 'completed' THEN 'completed'"
    " WHEN 'not_planned' THEN 'closed'"
    " WHEN 'duplicate' THEN 'closed'"
    " ELSE {col} END"
)


def _table(name: str, column_specs: list[tuple[str, sa.types.TypeEngine]]) -> Any:
    return sa.table(name, *(sa.column(name_, type_) for name_, type_ in column_specs))


def _as_datetime(value: Any) -> datetime | None:
    """SQLite 读出来是字符串，Postgres 读出来已经是 datetime。"""
    if value is None or isinstance(value, datetime):
        return value
    parsed = datetime.fromisoformat(str(value))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _as_uuid(value: Any) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def upgrade() -> None:
    op.create_table(
        "requirements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column(
            "status", sa.String(length=20), server_default="planned", nullable=False
        ),
        sa.Column(
            "priority", sa.String(length=10), server_default="medium", nullable=False
        ),
        sa.Column("is_public", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_id", sa.Integer(), nullable=True),
        sa.Column("completed_by_name", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('planned', 'started', 'completed')",
            name=op.f("ck_requirements_status"),
        ),
        sa.CheckConstraint(
            "priority IN ('high', 'medium', 'low')",
            name=op.f("ck_requirements_priority"),
        ),
        sa.ForeignKeyConstraint(
            ["completed_by_id"],
            ["users.id"],
            name=op.f("fk_requirements_completed_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_requirements")),
    )
    op.create_index(
        op.f("ix_requirements_status"), "requirements", ["status"], unique=False
    )
    op.create_index(
        "ix_requirements_public_status",
        "requirements",
        ["is_public", "status"],
        unique=False,
    )

    op.create_table(
        "post_requirements",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name=op.f("fk_post_requirements_post_id_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requirement_id"],
            ["requirements.id"],
            name=op.f("fk_post_requirements_requirement_id_requirements"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "post_id", "requirement_id", name=op.f("pk_post_requirements")
        ),
    )
    op.create_index(
        "ix_post_requirements_requirement_id",
        "post_requirements",
        ["requirement_id"],
        unique=False,
    )

    op.create_table(
        "requirement_assignees",
        sa.Column("requirement_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["requirement_id"],
            ["requirements.id"],
            name=op.f("fk_requirement_assignees_requirement_id_requirements"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_requirement_assignees_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "requirement_id", "user_id", name=op.f("pk_requirement_assignees")
        ),
    )
    op.create_index(
        op.f("ix_requirement_assignees_user_id"),
        "requirement_assignees",
        ["user_id"],
        unique=False,
    )

    # posts 新增三列。SQLite 的 batch 会重建表，所以先把数据搬到新列，再换约束：
    # 否则旧五态的行会在重建时直接撞上新 CHECK。
    with op.batch_alter_table("posts") as batch:
        batch.add_column(sa.Column("category", sa.String(length=20), nullable=True))
        batch.add_column(
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch.add_column(sa.Column("closed_by_id", sa.Integer(), nullable=True))

    # 旧五态 → (status, category)。单条 UPDATE 的右侧读的是旧值，顺序无影响。
    op.execute(
        sa.text(
            "UPDATE posts SET category = "
            + FORWARD_CATEGORY.format(col="status")
            + ", status = CASE WHEN status IN ('completed', 'closed')"
            " THEN 'closed' ELSE 'open' END"
        )
    )

    with op.batch_alter_table("posts") as batch:
        batch.drop_constraint(op.f("ck_posts_status"), type_="check")
        batch.create_check_constraint("status", "status IN ('open', 'closed')")
        batch.create_check_constraint(
            "category",
            "category IN ('backlog', 'planned', 'started', 'completed',"
            " 'not_planned', 'duplicate')",
        )
        batch.create_foreign_key(
            op.f("fk_posts_closed_by_id_users"),
            "users",
            ["closed_by_id"],
            ["id"],
            ondelete="SET NULL",
        )

    _backfill_requirements()
    _rewrite_timeline()

    op.drop_table("post_tasks")


def _backfill_requirements() -> None:
    """旧「每篇反馈一个任务」逐行变成需求项，并关联回原反馈。"""
    bind = op.get_bind()
    rows = list(
        bind.execute(
            sa.text(
                "SELECT t.post_id, t.assignee_id, t.assignee_name, t.accepted_at,"
                " t.completed_at, t.created_at, p.title"
                " FROM post_tasks t JOIN posts p ON p.id = t.post_id"
                " ORDER BY t.id"
            )
        )
    )
    if not rows:
        return

    requirement_rows: list[dict[str, Any]] = []
    link_rows: list[dict[str, Any]] = []
    assignee_rows: list[dict[str, Any]] = []

    for (
        post_id,
        assignee_id,
        assignee_name,
        accepted_at,
        completed_at,
        created_at,
        title,
    ) in rows:
        requirement_id = uuid.uuid4()
        started_at = _as_datetime(accepted_at)
        done_at = _as_datetime(completed_at)
        stamp = _as_datetime(created_at) or started_at
        requirement_rows.append(
            {
                "id": requirement_id,
                "title": title,
                "status": "completed" if done_at is not None else "started",
                "priority": "medium",
                "is_public": False,
                "started_at": started_at,
                "completed_at": done_at,
                "completed_by_id": assignee_id if done_at is not None else None,
                "completed_by_name": (assignee_name if done_at is not None else None),
                "created_at": stamp,
                "updated_at": stamp,
            }
        )
        link_rows.append(
            {"post_id": _as_uuid(post_id), "requirement_id": requirement_id}
        )
        if assignee_id is not None:
            assignee_rows.append(
                {
                    "requirement_id": requirement_id,
                    "user_id": assignee_id,
                    "name": assignee_name,
                }
            )

    bind.execute(
        sa.insert(
            _table(
                "requirements",
                [
                    ("id", sa.Uuid()),
                    ("title", sa.String()),
                    ("status", sa.String()),
                    ("priority", sa.String()),
                    ("is_public", sa.Boolean()),
                    ("started_at", sa.DateTime(timezone=True)),
                    ("completed_at", sa.DateTime(timezone=True)),
                    ("completed_by_id", sa.Integer()),
                    ("completed_by_name", sa.String()),
                    ("created_at", sa.DateTime(timezone=True)),
                    ("updated_at", sa.DateTime(timezone=True)),
                ],
            )
        ),
        requirement_rows,
    )
    bind.execute(
        sa.insert(
            _table(
                "post_requirements",
                [("post_id", sa.Uuid()), ("requirement_id", sa.Uuid())],
            )
        ),
        link_rows,
    )
    if assignee_rows:
        bind.execute(
            sa.insert(
                _table(
                    "requirement_assignees",
                    [
                        ("requirement_id", sa.Uuid()),
                        ("user_id", sa.Integer()),
                        ("name", sa.String()),
                    ],
                )
            ),
            assignee_rows,
        )


def _rewrite_timeline() -> None:
    """时间线事件收敛到新词汇：status_changed → category_changed，task_* 同理。"""
    op.execute(
        sa.text(
            "UPDATE post_timeline_events SET event_type = 'category_changed',"
            " from_status = "
            + FORWARD_EVENT_VALUE.format(col="from_status")
            + ", to_status = "
            + FORWARD_EVENT_VALUE.format(col="to_status")
            + " WHERE event_type = 'status_changed'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE post_timeline_events SET event_type = 'category_changed',"
            " to_status = 'started' WHERE event_type = 'task_accepted'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE post_timeline_events SET event_type = 'category_changed',"
            " to_status = 'completed' WHERE event_type = 'task_completed'"
        )
    )
    # `created` 事件当年把 to_status 写成 'open'；那是 status 值，不是分类值。
    op.execute(
        sa.text(
            "UPDATE post_timeline_events SET to_status = NULL"
            " WHERE event_type = 'created' AND to_status = 'open'"
        )
    )


def downgrade() -> None:
    """回到「每篇反馈一个任务」的旧模型。

    不可逆的信息（都写在注释里，不静默丢弃）：

    - 一条反馈关联多个需求项、一个需求项关联多条反馈的行**不生成** post_tasks；
    - 只有「单关联 + 单指派」的需求项能回填，其余丢弃；
    - `category` / `closed_at` 没有旧模型对应物：`closed` 回到 `closed`（`category=completed`
      的回到 `completed`），`open` 按 `planned` / `started` 还原，其余回到 `open`；
    - `duplicate` 只能还原成 `closed`；作者关闭与管理员关闭在旧模型里不可区分；
    - 时间线原始动作名（`task_accepted` / `task_completed`）无法还原，
      全部回到 `status_changed`，`open` 的 from/to 变成 NULL 之后无法恢复成字符串 `'open'`。
    """
    op.create_table(
        "post_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("assignee_id", sa.Integer(), nullable=True),
        sa.Column("assignee_name", sa.String(length=120), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name=op.f("fk_post_tasks_post_id_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["assignee_id"],
            ["users.id"],
            name=op.f("fk_post_tasks_assignee_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_post_tasks")),
        sa.UniqueConstraint("post_id", name=op.f("uq_post_tasks_post_id")),
    )
    _restore_post_tasks()

    op.execute(
        sa.text(
            "UPDATE post_timeline_events SET event_type = 'status_changed',"
            " from_status = "
            + BACKWARD_CATEGORY.format(col="from_status")
            + ", to_status = "
            + BACKWARD_CATEGORY.format(col="to_status")
            + " WHERE event_type = 'category_changed'"
        )
    )
    # 先把 CHECK 换回旧五态（此时数据还是 open/closed，旧 CHECK 也接受这两值），
    # 再把 status 写回五值，最后删列；顺序反了会在重述时撞上新 CHECK。
    with op.batch_alter_table("posts") as batch:
        batch.drop_constraint(op.f("ck_posts_category"), type_="check")
        batch.drop_constraint(op.f("ck_posts_status"), type_="check")
        batch.drop_constraint(op.f("fk_posts_closed_by_id_users"), type_="foreignkey")
        batch.create_check_constraint(
            "status",
            "status IN ('open', 'planned', 'in_progress', 'completed', 'closed')",
        )

    op.execute(
        sa.text(
            "UPDATE posts SET status = CASE"
            " WHEN status = 'closed' AND category = 'completed' THEN 'completed'"
            " WHEN status = 'closed' THEN 'closed'"
            " WHEN category = 'planned' THEN 'planned'"
            " WHEN category = 'started' THEN 'in_progress'"
            " ELSE 'open' END"
        )
    )

    with op.batch_alter_table("posts") as batch:
        batch.drop_column("closed_by_id")
        batch.drop_column("closed_at")
        batch.drop_column("category")

    op.drop_index(
        op.f("ix_requirement_assignees_user_id"), table_name="requirement_assignees"
    )
    op.drop_table("requirement_assignees")
    op.drop_index("ix_post_requirements_requirement_id", table_name="post_requirements")
    op.drop_table("post_requirements")
    op.drop_index("ix_requirements_public_status", table_name="requirements")
    op.drop_index(op.f("ix_requirements_status"), table_name="requirements")
    op.drop_table("requirements")


def _restore_post_tasks() -> None:
    """只回填可逆的行：需求项恰好关联一条反馈、最多一个指派人、该反馈还没有任务。"""
    bind = op.get_bind()
    rows = list(
        bind.execute(
            sa.text(
                "SELECT r.id, r.started_at, r.completed_at, r.created_at,"
                " pr.post_id, ra.user_id, ra.name"
                " FROM requirements r"
                " JOIN post_requirements pr ON pr.requirement_id = r.id"
                " LEFT JOIN requirement_assignees ra ON ra.requirement_id = r.id"
                " WHERE (SELECT COUNT(*) FROM post_requirements p2"
                "        WHERE p2.requirement_id = r.id) = 1"
                " ORDER BY r.created_at, r.id"
            )
        )
    )

    seen_posts: set[uuid.UUID] = set()
    task_rows: list[dict[str, Any]] = []
    for (
        _requirement_id,
        started_at,
        completed_at,
        created_at,
        post_id,
        user_id,
        name,
    ) in rows:
        post_uuid = _as_uuid(post_id)
        if post_uuid in seen_posts:
            continue
        seen_posts.add(post_uuid)
        stamp = _as_datetime(started_at) or _as_datetime(created_at)
        if stamp is None:
            continue
        task_rows.append(
            {
                "post_id": post_uuid,
                "assignee_id": user_id,
                "assignee_name": name or "（已删除）",
                "accepted_at": stamp,
                "completed_at": _as_datetime(completed_at),
                "created_at": stamp,
                "updated_at": stamp,
            }
        )
    if task_rows:
        bind.execute(
            sa.insert(
                _table(
                    "post_tasks",
                    [
                        ("post_id", sa.Uuid()),
                        ("assignee_id", sa.Integer()),
                        ("assignee_name", sa.String()),
                        ("accepted_at", sa.DateTime(timezone=True)),
                        ("completed_at", sa.DateTime(timezone=True)),
                        ("created_at", sa.DateTime(timezone=True)),
                        ("updated_at", sa.DateTime(timezone=True)),
                    ],
                )
            ),
            task_rows,
        )
