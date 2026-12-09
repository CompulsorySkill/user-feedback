"""需求项请求 / 响应模式。

管理员侧（`/v1/admin/requirements`）与公开路线图（`/v1/roadmap`）共存的字段差异：

- 公开接口**不含任何计数**（反馈条数、票数、评论数一律不给，见 spec D11）；
- 公开接口不含指派人、`is_public` 之外的任何管理字段。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_serializer, field_validator

from app.schemas.common import UTCModel, to_utc
from app.schemas.enums import (
    PostCategory,
    PostStatus,
    RequirementPriority,
    RequirementStatus,
)


class AssigneeRef(BaseModel):
    user_id: int
    name: str


class RequirementSummary(UTCModel):
    id: uuid.UUID
    title: str
    status: RequirementStatus
    priority: RequirementPriority
    is_public: bool
    assignees: list[AssigneeRef] = Field(default_factory=list)
    post_count: int = 0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    completed_by_name: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer("started_at", "completed_at")
    def _serialize_utc(self, value: datetime | None) -> str | None:
        utc_value = to_utc(value)
        return utc_value.isoformat() if utc_value is not None else None


class RequirementPostRef(BaseModel):
    """关联反馈的引用。公开详情页同样用这个形状，因此**不带任何计数**。"""

    post_id: uuid.UUID
    title: str
    board_slug: str
    category: PostCategory | None
    status: PostStatus


class RequirementLinkedPost(RequirementPostRef):
    """编辑页用的关联反馈：额外带创建时间，便于按并入先后展示。"""

    created_at: datetime


class RequirementDetail(RequirementSummary):
    content: dict[str, Any] | None = None
    posts: list[RequirementLinkedPost] = Field(default_factory=list)


class RequirementCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: dict[str, Any] | None = None
    priority: RequirementPriority = "medium"
    is_public: bool = False
    assignee_ids: list[int] = Field(default_factory=list, max_length=20)
    post_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("标题不能为空")
        return title


class RequirementUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: dict[str, Any] | None = None
    priority: RequirementPriority | None = None
    is_public: bool | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        title = value.strip()
        if not title:
            raise ValueError("标题不能为空")
        return title


class RequirementStatusRequest(BaseModel):
    status: RequirementStatus


class RequirementAssigneesRequest(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=20)


class RequirementPostsRequest(BaseModel):
    post_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class RoadmapItem(BaseModel):
    """公开路线图的卡片：标题 + 优先级 + 状态，不携带任何计数。"""

    id: uuid.UUID
    title: str
    status: RequirementStatus
    priority: RequirementPriority
    updated_at: datetime

    @field_serializer("updated_at")
    def _serialize_utc(self, value: datetime | None) -> str | None:
        utc_value = to_utc(value)
        return utc_value.isoformat() if utc_value is not None else None


class RoadmapResponse(BaseModel):
    planned: list[RoadmapItem] = Field(default_factory=list)
    started: list[RoadmapItem] = Field(default_factory=list)
    completed: list[RoadmapItem] = Field(default_factory=list)
    completed_next_cursor: str | None = None


class RoadmapDetail(RoadmapItem):
    content: dict[str, Any] | None = None
    related_posts: list[RequirementPostRef] = Field(default_factory=list)
    related_next_cursor: str | None = None
