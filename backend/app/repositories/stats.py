"""管理端数据统计的只读查询。

刻意**不接**身份过滤（`repositories/visibility.py`）：统计页是给管理员看全量的，
隐藏看板下的反馈也要计入。这不是遗漏，改之前先读 `docs/adr/0003-*`。
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Board,
    Comment,
    Post,
    Requirement,
    RequirementAssignee,
    User,
    Vote,
)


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

    async def count_by_category(
        self, *, board_id: int | None = None
    ) -> dict[str | None, int]:
        """按处置分类计数；`None` 键 = 未分类。仍可随看板下钻。"""
        stmt = select(Post.category, func.count(Post.id)).group_by(Post.category)
        if board_id is not None:
            stmt = stmt.where(Post.board_id == board_id)
        rows = await self.session.execute(stmt)
        return {category: int(count) for category, count in rows}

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
    # 需求项：以「需求项」为单位（与旧 post_tasks 的口径不同）
    # ------------------------------------------------------------------ #

    async def requirement_counts(self) -> tuple[int, int]:
        """（总数, 已完成）；未完成 = 总数 - 已完成。"""
        stmt = select(
            func.count(Requirement.id),
            func.coalesce(
                func.sum(case((Requirement.completed_at.is_not(None), 1), else_=0)),
                0,
            ),
        )
        total, done = (await self.session.execute(stmt)).one()
        return int(total), int(done)

    async def count_unassigned_requirements(self) -> int:
        """未完成且一个人都没指派的需求项数（取代旧的「被 @ 但没人接受」）。"""
        assigned = select(RequirementAssignee.requirement_id)
        stmt = select(func.count(Requirement.id)).where(
            Requirement.completed_at.is_(None),
            Requirement.id.not_in(assigned),
        )
        return int(await self.session.scalar(stmt) or 0)

    async def average_requirement_days(self) -> float | None:
        """已完成项的平均耗时（天）：从首次开工到完成；没开工就退回创建时间。"""
        started = func.coalesce(Requirement.started_at, Requirement.created_at)
        dialect = self._dialect()
        if dialect == "postgresql":
            delta = func.extract("epoch", Requirement.completed_at - started) / 86400.0
        else:
            delta = func.julianday(Requirement.completed_at) - func.julianday(started)
        stmt = select(func.avg(delta)).where(Requirement.completed_at.is_not(None))
        value = await self.session.scalar(stmt)
        return None if value is None else float(value)

    async def daily_requirement_flow(
        self, *, since: datetime
    ) -> tuple[dict[str, int], dict[str, int]]:
        """（每日新建, 每日完成）；零填充由 service 做。"""
        created_day = self._day_expr(Requirement.created_at)
        created_stmt = (
            select(created_day.label("day"), func.count(Requirement.id))
            .where(Requirement.created_at >= since)
            .group_by(created_day)
        )
        completed_day = self._day_expr(Requirement.completed_at)
        completed_stmt = (
            select(completed_day.label("day"), func.count(Requirement.id))
            .where(
                Requirement.completed_at.is_not(None),
                Requirement.completed_at >= since,
            )
            .group_by(completed_day)
        )
        created = {
            str(key): int(count)
            for key, count in await self.session.execute(created_stmt)
        }
        completed = {
            str(key): int(count)
            for key, count in await self.session.execute(completed_stmt)
        }
        return created, completed

    async def requirements_by_assignee(
        self, *, limit: int = 5
    ) -> list[tuple[str, int, int]]:
        """负责人榜单（名字, 已完成, 未完成）：多人指派下按**人**去重聚合。"""
        done = func.coalesce(
            func.sum(case((Requirement.completed_at.is_not(None), 1), else_=0)), 0
        )
        total = func.count(Requirement.id)
        stmt = (
            select(RequirementAssignee.name, done, total)
            .join(Requirement, Requirement.id == RequirementAssignee.requirement_id)
            .group_by(RequirementAssignee.name)
            .order_by(total.desc(), RequirementAssignee.name.asc())
            .limit(limit)
        )
        rows = await self.session.execute(stmt)
        return [
            (name, int(done_count), int(all_count))
            for name, done_count, all_count in rows
        ]


# 分类顺序固定：图表与图例都按它排，缺的档由 service 填 0。
# `None` = 未分类（数据库里是 NULL）。
CATEGORY_ORDER = (
    None,
    "backlog",
    "planned",
    "started",
    "completed",
    "not_planned",
    "duplicate",
)


def day_span(end: date, days: int) -> list[date]:
    """`end` 往前共 `days` 天，升序；`days` 就是序列长度。"""
    return [
        date.fromordinal(end.toordinal() - offset) for offset in range(days - 1, -1, -1)
    ]
