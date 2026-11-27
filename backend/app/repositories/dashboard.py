"""首页聚合计数（只读）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Board, Post
from app.repositories.visibility import board_view_condition


class DashboardRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def count_posts(
        self, *, since: datetime, role: str | None = None
    ) -> tuple[int, int, int]:
        """一次扫描拿到（总数, 未关闭, 窗口内新增）；用 case 而非 FILTER，两种方言都认。

        只统计当前身份看得见的看板：否则总数会把隐藏看板的存在漏出去。
        """
        stmt = select(
            func.count(Post.id),
            func.coalesce(func.sum(case((Post.status != "closed", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Post.created_at >= since, 1), else_=0)), 0),
        ).join(Board, Board.id == Post.board_id)
        condition = board_view_condition(role)
        if condition is not None:
            stmt = stmt.where(condition)
        result = await self.session.execute(stmt)
        total, unclosed, recent = result.one()
        return int(total), int(unclosed), int(recent)

    async def count_boards(self, role: str | None = None) -> int:
        stmt = select(func.count(Board.id))
        condition = board_view_condition(role)
        if condition is not None:
            stmt = stmt.where(condition)
        return int(await self.session.scalar(stmt) or 0)
