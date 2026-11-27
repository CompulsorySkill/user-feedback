"""首页聚合：统计口径集中在这里，路由与仓储都不各自解释「未关闭」「近 7 天」。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.identity import Identity
from app.repositories.dashboard import DashboardRepository
from app.schemas.dashboard import DashboardCounts, DashboardSummary
from app.services.announcements import AnnouncementService
from app.services.board_access import identity_role
from app.services.changelogs import ChangelogService
from app.services.posts import PostService

# 滚动窗口，不跟自然周/月对齐；与库里一致用 naive UTC。
RECENT_WINDOW = timedelta(days=7)
# 首页各块的条数上限；对外不开放参数，避免变成一个通用列表接口。
RECENT_POST_LIMIT = 8
RECENT_ANNOUNCEMENT_LIMIT = 3
RECENT_CHANGELOG_LIMIT = 5


class DashboardService:
    def __init__(
        self,
        session: AsyncSession,
        posts: PostService,
        announcements: AnnouncementService,
        changelogs: ChangelogService,
    ) -> None:
        self.repository = DashboardRepository(session)
        self.posts = posts
        self.announcements = announcements
        self.changelogs = changelogs

    async def counts(
        self, *, identity: Identity = None, now: datetime | None = None
    ) -> DashboardCounts:
        moment = (now or datetime.now(UTC)).replace(tzinfo=None)
        role = identity_role(identity)
        posts, unclosed, recent = await self.repository.count_posts(
            since=moment - RECENT_WINDOW, role=role
        )
        return DashboardCounts(
            posts=posts,
            unclosed=unclosed,
            recent=recent,
            boards=await self.repository.count_boards(role),
        )

    async def summary(
        self, *, identity: Identity = None, now: datetime | None = None
    ) -> DashboardSummary:
        return DashboardSummary(
            counts=await self.counts(identity=identity, now=now),
            recent_posts=await self.posts.recent(
                limit=RECENT_POST_LIMIT, identity=identity
            ),
            # 草稿谁都不给：首页面向所有人，管理员要看草稿请去各自列表页。
            announcements=(
                await self.announcements.list_entries(
                    limit=RECENT_ANNOUNCEMENT_LIMIT,
                    cursor_raw=None,
                    include_drafts=False,
                )
            ).items,
            changelogs=(
                await self.changelogs.list_entries(
                    limit=RECENT_CHANGELOG_LIMIT,
                    cursor_raw=None,
                    include_drafts=False,
                )
            ).items,
        )
