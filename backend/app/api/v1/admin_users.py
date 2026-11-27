"""管理员查看用户目录与系统管理员调整角色。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.deps import (
    AdminUserDep,
    AuditServiceDep,
    SystemAdminUserDep,
    UserServiceDep,
)
from app.core.roles import EffectiveRole
from app.schemas.common import Page
from app.schemas.user import AdminRoleUpdateRequest, AdminUserItem
from app.services.audit import request_ip

router = APIRouter(prefix="/admin/users", tags=["admin"])

LimitQuery = Annotated[int, Query(ge=1, le=100, description="每页条数")]
SearchQuery = Annotated[
    str | None,
    Query(min_length=1, max_length=100, description="按邮箱与显示名模糊搜索"),
]
RoleQuery = Annotated[
    EffectiveRole | None,
    Query(description="按有效角色筛选（system_admin 由 ADMIN_EMAILS 派生）"),
]


@router.get("", response_model=Page[AdminUserItem], summary="用户目录（管理员）")
async def list_users(
    admin: AdminUserDep,
    service: UserServiceDep,
    limit: LimitQuery = 30,
    before_id: int | None = None,
    q: SearchQuery = None,
    role: RoleQuery = None,
) -> Page[AdminUserItem]:
    return await service.list_page(limit=limit, before_id=before_id, query=q, role=role)


@router.patch(
    "/{user_id}/role",
    response_model=AdminUserItem,
    summary="调整用户角色（系统管理员）",
)
async def update_user_role(
    user_id: int,
    payload: AdminRoleUpdateRequest,
    request: Request,
    system_admin: SystemAdminUserDep,
    service: UserServiceDep,
    audit: AuditServiceDep,
) -> AdminUserItem:
    item, previous = await service.set_role(user_id, payload.role)
    await audit.record(
        action="user.role_change",
        actor=system_admin,
        target_type="user",
        target_id=user_id,
        detail={
            "email": item.email,
            "from": previous,
            "to": payload.role,
            "noop": previous == payload.role,
        },
        ip=request_ip(request),
    )
    return item
