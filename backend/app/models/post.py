"""反馈帖：富文本 JSON 为真相源，vote/comment 计数同事务维护。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

# 活跃度：只表示「还要不要管」。处置结论在 category 里。
POST_STATUSES = ("open", "closed")
# 分类 = 管理员对这条反馈的处置结论；NULL 表示还没人看过。
POST_CATEGORIES = (
    "backlog",
    "planned",
    "started",
    "completed",
    "not_planned",
    "duplicate",
)
# 进入终态（或作者主动关闭）之后 status 恒为 closed。
TERMINAL_CATEGORIES = ("completed", "not_planned", "duplicate")


def status_for(category: str | None, closed_at: datetime | None) -> str:
    """`status` 的唯一权威算法：category 终态或作者关闭 ⇒ closed。"""
    if closed_at is not None or category in TERMINAL_CATEGORIES:
        return "closed"
    return "open"


class Post(TimestampMixin, Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'closed')", name="status"),
        # NULL 不参与 CHECK 判定，因此「未分类」是合法值。
        CheckConstraint(
            "category IN ('backlog', 'planned', 'started', 'completed',"
            " 'not_planned', 'duplicate')",
            name="category",
        ),
        # keyset 分页 (board_id, created_at DESC, id DESC)：升序索引可反向扫描。
        Index("ix_posts_board_keyset", "board_id", "created_at", "id"),
        Index("ix_posts_status", "status"),
        Index("ix_posts_author_id", "author_id"),
        Index("ix_posts_anonymous_token", "anonymous_token"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    board_id: Mapped[int] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    excerpt: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default="open"
    )
    # 处置分类（可选）；status 由它派生，任何写路径都必须经 status_for() 重算。
    category: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # 作者主动关闭：与「我们决定不做」无关，因此不进 category。
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    closed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    anonymous_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 匿名发布时允许自填昵称；展示侧必须同时标注「匿名」。
    anonymous_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # 可选的联系方式（办公电话 / 联系人等，无格式要求）。
    # 只对作者本人（含匿名 cookie 持有者）与管理员可见，不进列表响应。
    contact: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # 用户主动勾选时保存的浏览器 / 操作系统环境信息。
    client_env: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    vote_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    comment_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
