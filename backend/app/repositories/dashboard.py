"""首页聚合计数（只读）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Board, Post


class DashboardRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def count_posts(self, *, since: datetime) -> tuple[int, int, int]:
        """一次扫描拿到（总数, 未关闭, 窗口内新增）；用 case 而非 FILTER，两种方言都认。"""
        result = await self.session.execute(
            select(
                func.count(Post.id),
                func.coalesce(func.sum(case((Post.status != "closed", 1), else_=0)), 0),
                func.coalesce(
                    func.sum(case((Post.created_at >= since, 1), else_=0)), 0
                ),
            )
        )
        total, unclosed, recent = result.one()
        return int(total), int(unclosed), int(recent)

    async def count_boards(self) -> int:
        return int(await self.session.scalar(select(func.count(Board.id))) or 0)
