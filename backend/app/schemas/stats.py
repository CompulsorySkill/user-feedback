"""管理端数据统计的响应模式。

`series` / `active_user_series` 用**自然日**分桶并按 `days` 零填充（缺失的日期由后端补齐），
前端只负责画。
"""

from __future__ import annotations

from datetime import date as DateType

from pydantic import BaseModel


class StatsCounts(BaseModel):
    """反馈口径四项 + 两个需求项数 + 活跃人数（登录 / 匿名分开）。"""

    posts: int
    unclosed: int
    closed: int
    recent: int
    active_users: int
    active_anonymous: int
    requirements_open: int
    requirements_done: int


class DailyPoint(BaseModel):
    date: DateType
    count: int


class ActivePoint(BaseModel):
    """每日活跃人数，按人拆开：`u<id>` / `anonymous` / `other`。"""

    date: DateType
    counts: dict[str, int]


class RequirementDailyPoint(BaseModel):
    date: DateType
    created: int
    completed: int


class AssigneeSlice(BaseModel):
    name: str
    open: int
    done: int


class CategorySlice(BaseModel):
    """`category` 为 null = 未分类。"""

    category: str | None
    count: int


class BoardSlice(BaseModel):
    slug: str
    name: str
    count: int


class ActiveUserSlice(BaseModel):
    """窗口内动作数最多的登录用户；`actions` = 发帖 + 评论 + 投票。"""

    user_id: int
    name: str
    actions: int


class RequirementStats(BaseModel):
    """需求项以「需求项」为单位；与反馈的 category 不做联动。"""

    total: int
    open: int
    done: int
    unassigned: int
    completion_rate: float
    avg_days: float | None


class BoardRef(BaseModel):
    """状态分布实际生效的看板筛选；未筛选时为 ``None``（未知 slug 也归为未筛选）。"""

    slug: str
    name: str


class StatsSummary(BaseModel):
    days: int
    board: BoardRef | None
    counts: StatsCounts
    series: list[DailyPoint]
    active_user_series: list[ActivePoint]
    top_users: list[ActiveUserSlice]
    requirements: RequirementStats
    requirement_series: list[RequirementDailyPoint]
    requirement_assignees: list[AssigneeSlice]
    category_breakdown: list[CategorySlice]
    board_breakdown: list[BoardSlice]
