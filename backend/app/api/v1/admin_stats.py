"""管理端数据统计。

`days` 只接受 7 / 30 / 90（见 `services/stats.py` 的 `ALLOWED_WINDOWS`），
其余一律 422 `INVALID_STATS_WINDOW`。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminUserDep, StatsServiceDep
from app.schemas.stats import StatsSummary

router = APIRouter(prefix="/admin/stats", tags=["admin"])

DaysQuery = Annotated[int, Query(description="统计窗口（天）：7 / 30 / 90，默认 30")]
BoardQuery = Annotated[
    str | None,
    Query(max_length=64, description="只让状态分布按看板筛选；未知 slug 视为未筛选"),
]


@router.get("", response_model=StatsSummary, summary="数据统计（管理员）")
async def read_stats(
    admin: AdminUserDep,
    service: StatsServiceDep,
    days: DaysQuery = 30,
    board: BoardQuery = None,
) -> StatsSummary:
    return await service.summary(days=days, board=board)
