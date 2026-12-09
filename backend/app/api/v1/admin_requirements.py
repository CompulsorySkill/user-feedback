"""管理员维护需求项（路线图的管理侧）。"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi import status as http_status

from app.api.deps import AdminUserDep, AuditServiceDep, RequirementServiceDep
from app.models import Requirement
from app.schemas.common import Page
from app.schemas.enums import RequirementPriority, RequirementStatus
from app.schemas.requirement import (
    RequirementAssigneesRequest,
    RequirementCreateRequest,
    RequirementDetail,
    RequirementPostsRequest,
    RequirementStatusRequest,
    RequirementSummary,
    RequirementUpdateRequest,
)
from app.services.audit import request_ip

router = APIRouter(prefix="/admin/requirements", tags=["admin"])

LimitQuery = Annotated[int, Query(ge=1, le=100, description="每页条数")]
StatusQuery = Annotated[
    list[RequirementStatus] | None,
    Query(description="按状态筛选，可重复传参；多个状态为 OR"),
]
PriorityQuery = Annotated[
    list[RequirementPriority] | None,
    Query(description="按优先级筛选，可重复传参；多个为 OR"),
]
PublicQuery = Annotated[bool | None, Query(description="只看已发布 / 只看未发布")]
AssigneeQuery = Annotated[
    str | None,
    Query(
        pattern="^(me|unassigned|[0-9]+)$",
        description="me=指派给我，unassigned=无人负责，或具体管理员 id",
    ),
]
PostQuery = Annotated[uuid.UUID | None, Query(description="只看关联了该反馈的需求项")]
SearchQuery = Annotated[
    str | None, Query(min_length=1, max_length=100, description="标题模糊搜索")
]


def _detail(requirement: RequirementDetail | Requirement) -> dict[str, object]:
    if isinstance(requirement, RequirementDetail):
        return {
            "title": requirement.title,
            "status": requirement.status,
            "priority": requirement.priority,
            "is_public": requirement.is_public,
        }
    return {
        "title": requirement.title,
        "status": requirement.status,
        "priority": requirement.priority,
        "is_public": requirement.is_public,
    }


@router.get("", response_model=Page[RequirementSummary], summary="需求项列表（管理员）")
async def list_requirements(
    admin: AdminUserDep,
    service: RequirementServiceDep,
    limit: LimitQuery = 30,
    before: str | None = None,
    status: StatusQuery = None,
    priority: PriorityQuery = None,
    is_public: PublicQuery = None,
    assignee: AssigneeQuery = None,
    post: PostQuery = None,
    q: SearchQuery = None,
) -> Page[RequirementSummary]:
    scope: Literal["me", "unassigned", "any"] = "any"
    assignee_id: int | None = None
    if assignee == "me":
        scope = "me"
    elif assignee == "unassigned":
        scope = "unassigned"
    elif assignee is not None:
        assignee_id = int(assignee)
    return await service.list_page(
        limit=limit,
        cursor_raw=before,
        statuses=list(status) if status else None,
        priorities=list(priority) if priority else None,
        is_public=is_public,
        assignee_scope=scope,
        viewer_id=admin.id,
        assignee_id=assignee_id,
        post_id=post,
        query=q,
    )


@router.post(
    "",
    response_model=RequirementDetail,
    status_code=http_status.HTTP_201_CREATED,
    summary="新建需求项（管理员）",
)
async def create_requirement(
    payload: RequirementCreateRequest,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail = await service.create(payload, admin)
    await audit.record(
        action="requirement.create",
        actor=admin,
        target_type="requirement",
        target_id=detail.id,
        detail={**_detail(detail), "post_ids": [str(p) for p in payload.post_ids]},
        ip=request_ip(request),
    )
    return detail


@router.get(
    "/{requirement_id}",
    response_model=RequirementDetail,
    summary="需求项详情（管理员）",
)
async def get_requirement(
    requirement_id: uuid.UUID,
    admin: AdminUserDep,
    service: RequirementServiceDep,
) -> RequirementDetail:
    return await service.detail(requirement_id)


@router.patch(
    "/{requirement_id}",
    response_model=RequirementDetail,
    summary="编辑需求项（管理员）",
)
async def update_requirement(
    requirement_id: uuid.UUID,
    payload: RequirementUpdateRequest,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail = await service.update(requirement_id, payload, admin)
    await audit.record(
        action="requirement.update",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail={
            **_detail(detail),
            "changed": [
                key for key, value in payload.model_dump().items() if value is not None
            ],
        },
        ip=request_ip(request),
    )
    return detail


@router.post(
    "/{requirement_id}/status",
    response_model=RequirementDetail,
    summary="变更需求项状态（管理员）",
)
async def change_requirement_status(
    requirement_id: uuid.UUID,
    payload: RequirementStatusRequest,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail, previous = await service.change_status(
        requirement_id, payload.status, admin
    )
    await audit.record(
        action="requirement.status",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail={**_detail(detail), "from": previous, "to": payload.status},
        ip=request_ip(request),
    )
    return detail


@router.put(
    "/{requirement_id}/assignees",
    response_model=RequirementDetail,
    summary="替换指派人（管理员）",
)
async def set_requirement_assignees(
    requirement_id: uuid.UUID,
    payload: RequirementAssigneesRequest,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail = await service.set_assignees(requirement_id, payload.user_ids, admin)
    await audit.record(
        action="requirement.assignees",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail={**_detail(detail), "user_ids": payload.user_ids},
        ip=request_ip(request),
    )
    return detail


@router.post(
    "/{requirement_id}/claim",
    response_model=RequirementDetail,
    summary="认领需求项（管理员，只能加自己）",
)
async def claim_requirement(
    requirement_id: uuid.UUID,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail = await service.claim(requirement_id, admin)
    await audit.record(
        action="requirement.claim",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail=_detail(detail),
        ip=request_ip(request),
    )
    return detail


@router.delete(
    "/{requirement_id}/claim",
    response_model=RequirementDetail,
    summary="退出需求项（管理员，只能删自己）",
)
async def unclaim_requirement(
    requirement_id: uuid.UUID,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail = await service.unclaim(requirement_id, admin)
    await audit.record(
        action="requirement.unclaim",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail=_detail(detail),
        ip=request_ip(request),
    )
    return detail


@router.put(
    "/{requirement_id}/posts",
    response_model=RequirementDetail,
    summary="替换关联反馈（管理员）",
)
async def set_requirement_posts(
    requirement_id: uuid.UUID,
    payload: RequirementPostsRequest,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> RequirementDetail:
    detail = await service.set_posts(requirement_id, payload.post_ids)
    await audit.record(
        action="requirement.posts",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail={
            **_detail(detail),
            "post_ids": [str(post_id) for post_id in payload.post_ids],
        },
        ip=request_ip(request),
    )
    return detail


@router.delete(
    "/{requirement_id}",
    status_code=http_status.HTTP_204_NO_CONTENT,
    summary="删除需求项（管理员）",
)
async def delete_requirement(
    requirement_id: uuid.UUID,
    request: Request,
    admin: AdminUserDep,
    service: RequirementServiceDep,
    audit: AuditServiceDep,
) -> Response:
    detail = await service.detail(requirement_id)
    await service.delete(requirement_id)
    await audit.record(
        action="requirement.delete",
        actor=admin,
        target_type="requirement",
        target_id=requirement_id,
        detail=_detail(detail),
        ip=request_ip(request),
    )
    return Response(status_code=http_status.HTTP_204_NO_CONTENT)
