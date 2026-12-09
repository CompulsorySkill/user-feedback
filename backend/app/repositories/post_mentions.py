"""提及投影数据访问：(post, user) 去重。

注意：任务权限已不再依赖 @ 提及（见 docs/adr/0004-requirement-items.md），
这里**没有读路径**，只保留写入，作为将来站内信系统的输入。
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PostMention


class PostMentionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_user_ids(self, post_id: uuid.UUID) -> set[int]:
        rows = await self.session.execute(
            select(PostMention.user_id).where(PostMention.post_id == post_id)
        )
        return set(rows.scalars().all())

    async def replace(self, post_id: uuid.UUID, user_ids: Iterable[int]) -> None:
        """按当前正文 + 评论重算：不再被提及的删掉，新出现的补上。"""
        wanted = set(user_ids)
        current = await self.list_user_ids(post_id)
        if stale := current - wanted:
            await self.session.execute(
                delete(PostMention).where(
                    PostMention.post_id == post_id,
                    PostMention.user_id.in_(stale),
                )
            )
        self.session.add_all(
            PostMention(post_id=post_id, user_id=user_id)
            for user_id in sorted(wanted - current)
        )

    async def add(self, post_id: uuid.UUID, user_ids: Iterable[int]) -> None:
        """新增提及（评论），已有记录保留原始提及时间。"""
        current = await self.list_user_ids(post_id)
        self.session.add_all(
            PostMention(post_id=post_id, user_id=user_id)
            for user_id in sorted(set(user_ids) - current)
        )
