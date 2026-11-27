"""用户目录项：角色是派生的有效角色（system_admin / admin / user）。"""

from __future__ import annotations

from datetime import datetime

from app.core.roles import EffectiveRole, StoredRole
from app.schemas.common import UTCModel


class AdminUserItem(UTCModel):
    id: int
    email: str
    display_name: str | None
    role: EffectiveRole
    # 系统管理员由 ADMIN_EMAILS 指定，界面不可改。
    is_system_admin: bool
    sso_provider: str | None
    post_count: int
    comment_count: int
    created_at: datetime


class AdminRoleUpdateRequest(UTCModel):
    """系统管理员调整角色；系统管理员本身只能由 ADMIN_EMAILS 决定。"""

    role: StoredRole
