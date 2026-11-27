"""看板：组织容器，承载「每个能力需要什么角色」的阈值。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# 能力键。新增能力 = 加到这里 + 给默认阈值，不需要迁移。
BOARD_CAPABILITIES = ("post", "vote", "comment")

# 角色是单调阶梯：anonymous < user < admin。管理员恒可，因此阈值不可能高于 admin，
# 「匿名能做 ⇒ 普通用户也能做 ⇒ 管理员也能做」是这条序的结构性结果，无需校验。
BOARD_ROLES = ("anonymous", "user", "admin")
ROLE_LEVEL = {role: level for level, role in enumerate(BOARD_ROLES)}

# 新看板默认三个能力都对匿名开放（与历史行为一致）。
DEFAULT_BOARD_PERMISSIONS: dict[str, str] = {
    capability: "anonymous" for capability in BOARD_CAPABILITIES
}


class Board(Base):
    __tablename__ = "boards"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 每个能力的最低角色（`{"post": "anonymous", "vote": "user", ...}`）。
    # 用单列 JSON 而不是「角色 × 能力」的布尔矩阵：后者会重复编码单调序，
    # 允许出现「匿名可发、登录用户不可发」这种非法组合。
    permissions: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: dict(DEFAULT_BOARD_PERMISSIONS),
        server_default=text(
            """'{"post": "anonymous", "vote": "anonymous", "comment": "anonymous"}'"""
        ),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
