"""反馈帖读路径响应模式与创建请求。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.board import BoardRef
from app.schemas.common import UTCModel
from app.schemas.enums import (
    PostCategory,
    PostStatus,
    PostTimelineEventType,
    RequirementPriority,
    RequirementStatus,
)
from app.schemas.tag import TagRef

__all__ = [
    "PostCategory",
    "PostRequirementRef",
    "PostStatus",
    "PostTimelineEventType",
    "RequirementPriority",
    "RequirementStatus",
]


class ClientEnvironment(BaseModel):
    """前端采集的浏览器 / 操作系统环境，字段与长度均受约束。"""

    user_agent: str | None = Field(default=None, max_length=512)
    platform: str | None = Field(default=None, max_length=128)
    language: str | None = Field(default=None, max_length=64)
    viewport: str | None = Field(default=None, max_length=32)
    timezone: str | None = Field(default=None, max_length=64)

    model_config = {"extra": "ignore"}


class PostSummary(UTCModel):
    id: uuid.UUID
    board_slug: str
    board_name: str
    title: str
    excerpt: str
    status: PostStatus
    category: PostCategory | None = None
    vote_count: int
    comment_count: int
    author_name: str | None
    anonymous_name: str | None
    is_anonymous: bool
    created_at: datetime
    updated_at: datetime
    tags: list[TagRef] = Field(default_factory=list)


class PostTimelineEvent(UTCModel):
    id: int
    event_type: PostTimelineEventType
    # 两列承载 category 值（NULL = 未分类），列名沿用历史命名。
    from_status: PostCategory | None
    to_status: PostCategory | None
    actor_name: str | None
    created_at: datetime


class PostNeighbor(UTCModel):
    """详情页左侧列表里的一条：只需要标题与链接用的 id。"""

    id: uuid.UUID
    title: str
    created_at: datetime


class PostNeighbors(BaseModel):
    """当前反馈前后的一段窗口；`previous` / `next` 均按时间正序。"""

    previous: list[PostNeighbor] = Field(default_factory=list)
    next: list[PostNeighbor] = Field(default_factory=list)


class PostReference(BaseModel):
    """正文中引用（postRef 节点）的其他反馈，渲染在正文末尾。"""

    id: uuid.UUID
    title: str


class PostRequirementRef(BaseModel):
    """反馈详情里的「相关需求项」摘要。"""

    id: uuid.UUID
    title: str
    status: RequirementStatus
    priority: RequirementPriority
    is_public: bool


class PostDetail(PostSummary):
    board: BoardRef
    content: dict[str, Any]
    environment: ClientEnvironment | None = None
    # 联系方式：只有作者本人（含匿名 cookie 持有者）与管理员能拿到，其他人恒为 None。
    contact: str | None = None
    # 服务端算好的能力位，前端只用于入口显隐：「我是谁」不再当作「我能做什么」。
    can_edit: bool = False
    # 作者的「不再需要了」单向关闭；与管理员设的 category 无关。
    can_close: bool = False
    # 看板层面的许可（与反馈是否 closed 无关，前端仍需自己判断 closed）。
    can_act: bool = False
    can_manage_category: bool = False
    can_manage_requirements: bool = False
    can_reopen: bool = False
    # 作者主动关闭的时间；管理员把分类置为终态不会写它。
    closed_at: datetime | None = None
    timeline: list[PostTimelineEvent] = Field(default_factory=list)
    # 关联需求项：非管理员只拿到 is_public 的那些。
    requirements: list[PostRequirementRef] = Field(default_factory=list)
    references: list[PostReference] = Field(default_factory=list)


class AuthorFacet(BaseModel):
    """筛选器用的作者候选：登录作者显示名或匿名昵称。"""

    name: str
    post_count: int


class PostCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: dict[str, Any]
    anonymous_name: str | None = Field(default=None, max_length=50)
    # 可选的联系方式，无格式校验；去空白后空串视为未填。
    contact: str | None = Field(default=None, max_length=200)
    environment: ClientEnvironment | None = None
    tags: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("标题不能为空")
        return title

    @field_validator("anonymous_name", "contact")
    @classmethod
    def _normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        return text or None


class PostCategoryUpdate(BaseModel):
    """管理员设置处置分类；null = 未分类。`status` 由服务端派生，不接受写入。"""

    category: PostCategory | None = None


class PostUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: dict[str, Any] | None = None
    tags: list[str] | None = Field(default=None, max_length=5)
    # 迁移所属看板；只能移到公开看板，None 表示不改。
    board_slug: str | None = Field(default=None, max_length=64)
    # None 表示不改；空串表示清空已填的联系方式。
    contact: str | None = Field(default=None, max_length=200)

    @field_validator("contact")
    @classmethod
    def _strip_optional_contact(cls, value: str | None) -> str | None:
        # 只去空白，不把空串折成 None：update() 用「非 None」表示「本次要改」。
        return None if value is None else value.strip()

    @field_validator("title")
    @classmethod
    def _strip_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        title = value.strip()
        if not title:
            raise ValueError("标题不能为空")
        return title
