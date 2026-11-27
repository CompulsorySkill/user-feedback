"""看板读路径响应模式与管理员写请求。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.board import ROLE_LEVEL as BOARD_ROLE_LEVEL
from app.schemas.common import UTCModel

SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])$"

# 每个能力所需的最低角色；管理员恒可，所以没有比 admin 更高的档。
BoardRole = Literal["anonymous", "user", "admin"]


class BoardPermissions(BaseModel):
    """两个阈值：能不能看见（view）、能不能参与（act = 发布 + 投票 + 评论）。"""

    view: BoardRole = "anonymous"
    act: BoardRole = "anonymous"

    @model_validator(mode="after")
    def _act_not_looser_than_view(self) -> BoardPermissions:
        if BOARD_ROLE_LEVEL[self.act] < BOARD_ROLE_LEVEL[self.view]:
            raise ValueError("「可参与」不能比「可查看」更宽松")
        return self


class BoardSummary(UTCModel):
    id: int
    slug: str
    name: str
    description: str | None
    # 看板配置的阈值（与看者无关）。
    permissions: BoardPermissions
    # 服务端按当前身份算好的能力位，前端只用于入口显隐。
    can_view: bool = False
    can_act: bool = False
    post_count: int
    created_at: datetime


class BoardRef(BaseModel):
    id: int
    slug: str
    name: str


class BoardCreateRequest(BaseModel):
    slug: str = Field(min_length=2, max_length=64, pattern=SLUG_PATTERN)
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    permissions: BoardPermissions = Field(default_factory=BoardPermissions)

    @field_validator("slug", mode="before")
    @classmethod
    def _normalize_slug(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("看板名称不能为空")
        return name

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        description = value.strip()
        return description or None


class BoardPermissionsUpdate(BaseModel):
    """只改传入的能力；缺省的能力保持原值。"""

    view: BoardRole | None = None
    act: BoardRole | None = None


class BoardUpdateRequest(BaseModel):
    slug: str | None = Field(
        default=None, min_length=2, max_length=64, pattern=SLUG_PATTERN
    )
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    permissions: BoardPermissionsUpdate | None = None

    @field_validator("slug", mode="before")
    @classmethod
    def _normalize_slug(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if not name:
            raise ValueError("看板名称不能为空")
        return name

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        description = value.strip()
        return description or None
