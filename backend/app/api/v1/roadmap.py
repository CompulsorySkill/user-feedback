"""公开路线图：匿名可读，只含 is_public 的需求项，**不返回任何计数**。"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import IdentityDep, RequirementServiceDep
from app.schemas.requirement import RoadmapDetail, RoadmapResponse

router = APIRouter(prefix="/roadmap", tags=["roadmap"])

CompletedCursorQuery = Annotated[
    str | None, Query(description="「已上线」列表的上一页游标")
]
RelatedCursorQuery = Annotated[
    str | None, Query(description="相关反馈列表的上一页游标")
]


@router.get("", response_model=RoadmapResponse, summary="公开路线图")
async def get_roadmap(
    service: RequirementServiceDep,
    identity: IdentityDep,
    completed_cursor: CompletedCursorQuery = None,
) -> RoadmapResponse:
    return await service.roadmap(
        identity=identity, completed_cursor_raw=completed_cursor
    )


@router.get("/{requirement_id}", response_model=RoadmapDetail, summary="公开需求项详情")
async def get_roadmap_item(
    requirement_id: uuid.UUID,
    service: RequirementServiceDep,
    identity: IdentityDep,
    related_cursor: RelatedCursorQuery = None,
) -> RoadmapDetail:
    return await service.public_detail(
        requirement_id, identity=identity, related_cursor_raw=related_cursor
    )
