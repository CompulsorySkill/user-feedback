"""首页（dashboard）响应模式：逐票扩展，只增不改。

`counts`：整体计数；后续票在同一响应里加看板、最近反馈、公告、更新日志。
"""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.announcement import AnnouncementSummary
from app.schemas.changelog import ChangelogSummary
from app.schemas.post import PostSummary


class DashboardCounts(BaseModel):
    """四项口径：反馈总数 / 未关闭 / 近 7 天新增 / 看板数。"""

    posts: int
    unclosed: int
    recent: int
    boards: int


class DashboardSummary(BaseModel):
    counts: DashboardCounts
    recent_posts: list[PostSummary]
    announcements: list[AnnouncementSummary]
    changelogs: list[ChangelogSummary]
