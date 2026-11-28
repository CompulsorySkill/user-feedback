"""管理端数据统计的只读查询。

刻意**不接**身份过滤（`repositories/visibility.py`）：统计页是给管理员看全量的，
隐藏看板下的反馈也要计入。这不是遗漏，改之前先读 `docs/adr/0003-*`。
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Board, Comment, Post, PostMention, PostTask, User, Vote


class StatsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _dialect(self) -> str:
        bind = self.session.bind
        return bind.dialect.name if bind is not None else ""

    def _day_expr(self, column):
        """把时间列截成 `YYYY-MM-DD`：两种方言没有共同的字符串函数。"""
        dialect = self._dialect()
        if dialect == "postgresql":
            return func.to_char(column, "YYYY-MM-DD")
        if dialect == "sqlite":
            return func.strftime("%Y-%m-%d", column)
        # 其它方言走最通用的 CAST；测试与生产只用上面两种。
        return cast(column, Date)

    async def count_posts(
        self, *, since: datetime, board_id: int | None = None
    ) -> tuple[int, int, int]:
        """（总数, 未关闭, 窗口内新增）。

        **不接身份**：不复用 `DashboardRepository.count_posts`，因为那个的口径是
        「当前身份能看见的看板」，在统计页会把隐藏看板悄悄减掉。
        传 `board_id` 时只看该看板（看板视角）。
        """
        stmt = select(
            func.count(Post.id),
            func.coalesce(func.sum(case((Post.status != "closed", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Post.created_at >= since, 1), else_=0)), 0),
        )
        if board_id is not None:
            stmt = stmt.where(Post.board_id == board_id)
        result = await self.session.execute(stmt)
        total, unclosed, recent = result.one()
        return int(total), int(unclosed), int(recent)

    async def daily_counts(
        self, *, since: datetime, board_id: int | None = None
    ) -> dict[str, int]:
        """窗口内按天计数，只返回有数据的日期；零填充由 service 做。"""
        day = self._day_expr(Post.created_at)
        stmt = (
            select(day.label("day"), func.count(Post.id))
            .where(Post.created_at >= since)
            .group_by(day)
        )
        if board_id is not None:
            stmt = stmt.where(Post.board_id == board_id)
        rows = await self.session.execute(stmt)
        return {str(key): int(count) for key, count in rows}

    async def count_by_status(self, *, board_id: int | None = None) -> dict[str, int]:
        """按状态计数；传 board_id 时只统计该看板（状态分布的下钻）。"""
        stmt = select(Post.status, func.count(Post.id)).group_by(Post.status)
        if board_id is not None:
            stmt = stmt.where(Post.board_id == board_id)
        rows = await self.session.execute(stmt)
        return {status: int(count) for status, count in rows}

    async def get_board(self, slug: str) -> tuple[int, str] | None:
        """按 slug 取（id, name）；未知 slug 由 service 当作「未筛选」。"""
        row = await self.session.execute(
            select(Board.id, Board.name).where(Board.slug == slug)
        )
        found = row.first()
        return None if found is None else (int(found[0]), str(found[1]))

    async def count_by_board(self) -> list[tuple[str, str, int]]:
        """每个看板的反馈数，含 0；按数量倒序、看板名升序，保证渲染稳定。"""
        total = func.count(Post.id)
        stmt = (
            select(Board.slug, Board.name, total)
            .outerjoin(Post, Post.board_id == Board.id)
            .group_by(Board.id, Board.slug, Board.name)
            .order_by(total.desc(), Board.name.asc())
        )
        rows = await self.session.execute(stmt)
        return [(slug, name, int(count)) for slug, name, count in rows]

    # ------------------------------------------------------------------ #
    # 活跃用户：只算登录用户（匿名 token 无法跨设备识别，也不算「用户」）
    # ------------------------------------------------------------------ #

    def _activity(self):
        """三处动作合并成 (created_at, user_id)，匿名行天然被 `IS NOT NULL` 挡掉。"""
        parts = [
            select(Post.created_at.label("at"), Post.author_id.label("user_id")).where(
                Post.author_id.is_not(None)
            ),
            select(
                Comment.created_at.label("at"), Comment.author_id.label("user_id")
            ).where(Comment.author_id.is_not(None)),
            select(Vote.created_at.label("at"), Vote.user_id.label("user_id")).where(
                Vote.user_id.is_not(None)
            ),
        ]
        return parts[0].union_all(*parts[1:]).subquery()

    async def daily_active_users(self, *, since: datetime) -> dict[str, int]:
        activity = self._activity()
        day = self._day_expr(activity.c.at)
        stmt = (
            select(day.label("day"), func.count(func.distinct(activity.c.user_id)))
            .where(activity.c.at >= since)
            .group_by(day)
        )
        rows = await self.session.execute(stmt)
        return {str(key): int(count) for key, count in rows}

    async def daily_active_by_user(self, *, since: datetime) -> set[tuple[str, int]]:
        """窗口内「哪一天有哪些登录用户在场」；同一人当天多次只出现一次。"""
        activity = self._activity()
        day = self._day_expr(activity.c.at)
        stmt = (
            select(day.label("day"), activity.c.user_id)
            .where(activity.c.at >= since)
            .group_by(day, activity.c.user_id)
        )
        rows = await self.session.execute(stmt)
        return {(str(day_key), int(user_id)) for day_key, user_id in rows}

    def _anonymous_activity(self):
        """匿名侧：三处 token 合并，没有 token 的行不计（那是数据异常）。"""
        parts = [
            select(
                Post.created_at.label("at"),
                Post.anonymous_token.label("token"),
            ).where(Post.anonymous_token.is_not(None)),
            select(
                Comment.created_at.label("at"),
                Comment.anonymous_token.label("token"),
            ).where(Comment.anonymous_token.is_not(None)),
            select(
                Vote.created_at.label("at"), Vote.anonymous_token.label("token")
            ).where(Vote.anonymous_token.is_not(None)),
        ]
        return parts[0].union_all(*parts[1:]).subquery()

    async def daily_active_anonymous(self, *, since: datetime) -> dict[str, int]:
        activity = self._anonymous_activity()
        day = self._day_expr(activity.c.at)
        stmt = (
            select(day.label("day"), func.count(func.distinct(activity.c.token)))
            .where(activity.c.at >= since)
            .group_by(day)
        )
        rows = await self.session.execute(stmt)
        return {str(key): int(count) for key, count in rows}

    async def count_active_anonymous(self, *, since: datetime) -> int:
        activity = self._anonymous_activity()
        stmt = select(func.count(func.distinct(activity.c.token))).where(
            activity.c.at >= since
        )
        return int(await self.session.scalar(stmt) or 0)

    async def count_active_users(self, *, since: datetime) -> int:
        activity = self._activity()
        stmt = select(func.count(func.distinct(activity.c.user_id))).where(
            activity.c.at >= since
        )
        return int(await self.session.scalar(stmt) or 0)

    async def top_active_users(
        self, *, since: datetime, limit: int = 5
    ) -> list[tuple[int, str, int]]:
        """窗口内动作数最多的登录用户；同数按 user_id 升序，保证顺序稳定。"""
        activity = self._activity()
        actions = func.count().label("actions")
        stmt = (
            select(activity.c.user_id, User.display_name, User.email, actions)
            .join(User, User.id == activity.c.user_id)
            .where(activity.c.at >= since)
            .group_by(activity.c.user_id, User.display_name, User.email)
            .order_by(actions.desc(), activity.c.user_id.asc())
            .limit(limit)
        )
        rows = await self.session.execute(stmt)
        return [
            (int(user_id), display_name or email, int(count))
            for user_id, display_name, email, count in rows
        ]

    # ------------------------------------------------------------------ #
    # 任务：以「反馈」为单位（post_tasks 每篇最多一行）
    # ------------------------------------------------------------------ #

    async def task_counts(self) -> tuple[int, int]:
        """（总数, 已完成）；未完成 = 总数 - 已完成。"""
        stmt = select(
            func.count(PostTask.id),
            func.coalesce(
                func.sum(case((PostTask.completed_at.is_not(None), 1), else_=0)), 0
            ),
        )
        total, done = (await self.session.execute(stmt)).one()
        return int(total), int(done)

    async def count_pending_tasks(self) -> int:
        """被 @ 过但还没有人接受的反馈数（同一篇被 @ 多次只算一条）。"""
        accepted = select(PostTask.post_id)
        stmt = select(func.count(func.distinct(PostMention.post_id))).where(
            PostMention.post_id.not_in(accepted)
        )
        return int(await self.session.scalar(stmt) or 0)

    async def average_task_days(self) -> float | None:
        """已完成任务的平均耗时（天）；无已完成时为 None。"""
        dialect = self._dialect()
        if dialect == "sqlite":
            delta = func.julianday(PostTask.completed_at) - func.julianday(
                PostTask.accepted_at
            )
        elif dialect == "postgresql":
            delta = (
                func.extract("epoch", PostTask.completed_at - PostTask.accepted_at)
                / 86400.0
            )
        else:
            delta = func.julianday(PostTask.completed_at) - func.julianday(
                PostTask.accepted_at
            )
        stmt = select(func.avg(delta)).where(PostTask.completed_at.is_not(None))
        value = await self.session.scalar(stmt)
        return None if value is None else float(value)

    async def daily_task_flow(
        self, *, since: datetime
    ) -> tuple[dict[str, int], dict[str, int]]:
        """（每日接受, 每日完成）；两张图共用日期轴，零填充由 service 做。"""
        accepted_day = self._day_expr(PostTask.accepted_at)
        accepted_stmt = (
            select(accepted_day.label("day"), func.count(PostTask.id))
            .where(PostTask.accepted_at >= since)
            .group_by(accepted_day)
        )
        completed_day = self._day_expr(PostTask.completed_at)
        completed_stmt = (
            select(completed_day.label("day"), func.count(PostTask.id))
            .where(PostTask.completed_at.is_not(None), PostTask.completed_at >= since)
            .group_by(completed_day)
        )
        accepted = {
            str(key): int(count)
            for key, count in await self.session.execute(accepted_stmt)
        }
        completed = {
            str(key): int(count)
            for key, count in await self.session.execute(completed_stmt)
        }
        return accepted, completed

    async def tasks_by_assignee(self, *, limit: int = 5) -> list[tuple[str, int, int]]:
        """负责人榜单（未完成 / 已完成）；用名字快照分组，成员被删也还在。"""
        total = func.count(PostTask.id)
        done = func.coalesce(
            func.sum(case((PostTask.completed_at.is_not(None), 1), else_=0)), 0
        )
        stmt = (
            select(PostTask.assignee_name, done, total)
            .group_by(PostTask.assignee_name)
            .order_by(total.desc(), PostTask.assignee_name.asc())
            .limit(limit)
        )
        rows = await self.session.execute(stmt)
        return [
            (name, int(done_count), int(all_count))
            for name, done_count, all_count in rows
        ]


# 状态顺序固定：图表与图例都按它排，缺的档由 service 填 0。
STATUS_ORDER = ("open", "planned", "in_progress", "completed", "closed")


def day_span(end: date, days: int) -> list[date]:
    """`end` 往前共 `days` 天，升序；`days` 就是序列长度。"""
    return [
        date.fromordinal(end.toordinal() - offset) for offset in range(days - 1, -1, -1)
    ]
