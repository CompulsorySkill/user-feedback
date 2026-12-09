"""需求项：工作的最小单位。

与反馈是**多对多纯关联**（`post_requirements`），也可以完全没有反馈独立存在。
`status` 与 `posts.category` 是两个独立事实：前者是「这块工作做到哪」，后者是
「我们怎么处置那条反馈」，刻意不做联动（见 docs/adr/0004-requirement-items.md）。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

REQUIREMENT_STATUSES = ("planned", "started", "completed")
REQUIREMENT_PRIORITIES = ("high", "medium", "low")


class Requirement(TimestampMixin, Base):
    __tablename__ = "requirements"
    __table_args__ = (
        CheckConstraint("status IN ('planned', 'started', 'completed')", name="status"),
        CheckConstraint("priority IN ('high', 'medium', 'low')", name="priority"),
        Index("ix_requirements_status", "status"),
        # 公开路线图按 (is_public, status) 取三栏，其余筛选走主键 / created_at。
        Index("ix_requirements_public_status", "is_public", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # 富文本正文：只存 object key，白名单与反馈正文一致。
    content: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="planned", server_default="planned"
    )
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, default="medium", server_default="medium"
    )
    # 是否出现在公开路线图。不继承反馈 / 看板的可见性，撤销即对外 404。
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # 首次进入 started 时写一次，回退到 planned 也不清空（平均耗时要用它）。
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # 完成人名字快照：成员被删后仍能展示（与旧 post_tasks.assignee_name 的习惯一致）。
    completed_by_name: Mapped[str | None] = mapped_column(String(120), nullable=True)


class PostRequirement(Base):
    """反馈 ↔ 需求项。无角色、无排序，只有「关联上了」这一个事实。"""

    __tablename__ = "post_requirements"
    __table_args__ = (Index("ix_post_requirements_requirement_id", "requirement_id"),)

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RequirementAssignee(Base):
    """需求项指派：多人 + 名字快照；完成是项级单一事实，不在这里记。"""

    __tablename__ = "requirement_assignees"
    __table_args__ = (Index("ix_requirement_assignees_user_id", "user_id"),)

    requirement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
