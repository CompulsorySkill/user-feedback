"""管理员任务面板：反馈与任务进度。"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import AdminTaskServiceDep, AdminUserDep
from app.schemas.admin_task import AdminTaskItem
from app.schemas.common import Page

router = APIRouter(prefix="/admin/tasks", tags=["admin"])

LimitQuery = Annotated[int, Query(ge=1, le=100, description="每页条数")]
ScopeQuery = Annotated[
    Literal["mine", "all"],
    Query(description="mine：与我相关（被提及 / 我接下的）；all：全站任务"),
]
TaskStateQuery = Annotated[
    Literal["pending", "active", "done"] | None,
    Query(description="任务状态：未接受 / 进行中 / 已完成"),
]
BoardQuery = Annotated[str | None, Query(max_length=64, description="按看板 slug 筛选")]
IncludeClosedQuery = Annotated[
    bool, Query(description="是否包含已关闭的反馈，默认只看未关闭")
]


@router.get("", response_model=Page[AdminTaskItem], summary="任务面板（管理员）")
async def list_tasks(
    admin: AdminUserDep,
    service: AdminTaskServiceDep,
    limit: LimitQuery = 30,
    before: str | None = None,
    scope: ScopeQuery = "mine",
    task_state: TaskStateQuery = None,
    board: BoardQuery = None,
    include_closed: IncludeClosedQuery = False,
) -> Page[AdminTaskItem]:
    """默认只看与自己相关（被 @ 或我接下）且未关闭的反馈；`scope=all` 看全站任务。"""
    return await service.list_page(
        viewer_id=admin.id,
        limit=limit,
        scope=scope,
        cursor_raw=before,
        task_state=task_state,
        board_slug=board,
        include_closed=include_closed,
    )
