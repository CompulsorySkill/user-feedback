"""管理端数据统计：窗口校验、零填充与固定顺序都在这里收口。"""

from __future__ import annotations

from datetime import UTC, datetime, time

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppException
from app.repositories.stats import CATEGORY_ORDER, StatsRepository, day_span
from app.schemas.stats import (
    ActivePoint,
    ActiveUserSlice,
    AssigneeSlice,
    BoardRef,
    BoardSlice,
    CategorySlice,
    DailyPoint,
    RequirementDailyPoint,
    RequirementStats,
    StatsCounts,
    StatsSummary,
)
from app.services.dashboard import RECENT_WINDOW

# 只开放这三档：图表刻度与「近 7 天新增」口径都按这几个窗口设计过，不接任意值。
ALLOWED_WINDOWS = (7, 30, 90)
DEFAULT_WINDOW = 30

# 活跃榜固定 Top 5：再多就把统计页变成排行榜。
TOP_USER_LIMIT = 5


class StatsService:
    def __init__(self, session: AsyncSession, repository: StatsRepository) -> None:
        self.session = session
        self.stats = repository

    async def summary(
        self,
        *,
        days: int = DEFAULT_WINDOW,
        board: str | None = None,
        now: datetime | None = None,
    ) -> StatsSummary:
        if days not in ALLOWED_WINDOWS:
            raise AppException(
                422,
                code="INVALID_STATS_WINDOW",
                detail="统计窗口只支持 7 / 30 / 90 天",
            )

        moment = now or datetime.now(UTC)
        naive = moment.replace(tzinfo=None)
        today = moment.date()
        span = day_span(today, days)
        # 窗口从第一天的 00:00 起算（自然日），与首页的滚动 7×24h 刻意不同。
        window_start = datetime.combine(span[0], time.min)

        # 看板筛选作用于「反馈口径」：指标卡 + 趋势 + 状态分布。
        # 活跃用户 / 任务 / 看板分布保持全站；未知 slug 一律当「未筛选」。
        selected = await self.stats.get_board(board) if board else None
        board_id = selected[0] if selected is not None else None

        posts, unclosed, recent = await self.stats.count_posts(
            since=naive - RECENT_WINDOW, board_id=board_id
        )
        daily = await self.stats.daily_counts(since=window_start, board_id=board_id)
        by_status = await self.stats.count_by_category(board_id=board_id)
        active_daily = await self.stats.daily_active_by_user(since=window_start)
        anonymous_daily = await self.stats.daily_active_anonymous(since=window_start)
        active_users = await self.stats.count_active_users(since=window_start)
        active_anonymous = await self.stats.count_active_anonymous(since=window_start)
        top_users = await self.stats.top_active_users(
            since=window_start, limit=TOP_USER_LIMIT
        )
        top_ids = {user_id for user_id, _name, _actions in top_users}
        by_board = await self.stats.count_by_board()
        task_total, task_done = await self.stats.requirement_counts()
        task_pending = await self.stats.count_unassigned_requirements()
        task_avg = await self.stats.average_requirement_days()
        task_created, task_completed = await self.stats.daily_requirement_flow(
            since=window_start
        )
        task_assignees = await self.stats.requirements_by_assignee(limit=TOP_USER_LIMIT)

        # 每日活跃人拆到人：Top 5 各自一根，其他登录用户合一根，匿名单独一根。
        per_day: dict[str, dict[str, int]] = {day.isoformat(): {} for day in span}
        for day_key, user_id in active_daily:
            bucket = per_day.setdefault(day_key, {})
            key = f"u{user_id}" if user_id in top_ids else "other"
            bucket[key] = bucket.get(key, 0) + 1
        for day_key, count in anonymous_daily.items():
            per_day.setdefault(day_key, {})["anonymous"] = count

        return StatsSummary(
            days=days,
            board=(
                None
                if selected is None
                else BoardRef(slug=board or "", name=selected[1])
            ),
            counts=StatsCounts(
                posts=posts,
                unclosed=unclosed,
                closed=posts - unclosed,
                recent=recent,
                active_users=active_users,
                active_anonymous=active_anonymous,
                requirements_open=task_total - task_done,
                requirements_done=task_done,
            ),
            series=[
                DailyPoint(date=day, count=daily.get(day.isoformat(), 0))
                for day in span
            ],
            active_user_series=[
                ActivePoint(
                    date=day,
                    counts={
                        key: value
                        for key, value in per_day.get(day.isoformat(), {}).items()
                    },
                )
                for day in span
            ],
            requirement_series=[
                RequirementDailyPoint(
                    date=day,
                    created=task_created.get(day.isoformat(), 0),
                    completed=task_completed.get(day.isoformat(), 0),
                )
                for day in span
            ],
            requirement_assignees=[
                AssigneeSlice(name=name, done=done, open=total - done)
                for name, done, total in task_assignees
            ],
            top_users=[
                ActiveUserSlice(user_id=user_id, name=name, actions=actions)
                for user_id, name, actions in top_users
            ],
            requirements=RequirementStats(
                total=task_total,
                open=task_total - task_done,
                done=task_done,
                unassigned=task_pending,
                completion_rate=round(task_done / task_total, 4) if task_total else 0.0,
                avg_days=None if task_avg is None else round(task_avg, 1),
            ),
            category_breakdown=[
                CategorySlice(category=category, count=by_status.get(category, 0))
                for category in CATEGORY_ORDER
            ],
            board_breakdown=[
                BoardSlice(slug=slug, name=name, count=count)
                for slug, name, count in by_board
            ],
        )
