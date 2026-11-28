"""提及投影数据访问：(post, user) 去重，按反馈创建时间 keyset 分页。"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Literal

from sqlalchemy import Select, and_, delete, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Cursor
from app.models import Board, Post, PostMention, PostTask

TaskState = str
# mine：提及我 或 我接下的任务；all：全站有任务可言的反馈。
TaskScope = Literal["mine", "all"]

# (反馈, 看板 slug, 看板名, 任务或 None, 我对该反馈的首次提及时间或 None)
AdminTaskRow = tuple[Post, str, str, PostTask | None, datetime | None]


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

    def _task_rows(self, viewer_id: int) -> Select:
        """任务面板的行：反馈 + 看板 + 任务 + 「我」的提及时间（未被提及为 NULL）。"""
        mine = and_(PostMention.post_id == Post.id, PostMention.user_id == viewer_id)
        return (
            select(Post, Board.slug, Board.name, PostTask, PostMention.created_at)
            .join(Board, Board.id == Post.board_id)
            .outerjoin(PostTask, PostTask.post_id == Post.id)
            .outerjoin(PostMention, mine)
        )

    async def list_tasks(
        self,
        viewer_id: int,
        *,
        limit: int,
        scope: TaskScope = "mine",
        statuses: Sequence[str] | None = None,
        task_state: TaskState | None = None,
        board_slug: str | None = None,
        cursor: Cursor | None = None,
    ) -> list[AdminTaskRow]:
        stmt = self._task_rows(viewer_id)
        if scope == "mine":
            # 我接下的任务也算「我的」，即使之后正文里把我的提及编辑掉了。
            stmt = stmt.where(
                or_(
                    PostMention.post_id.is_not(None),
                    PostTask.assignee_id == viewer_id,
                )
            )
        else:
            # 全站范围只列「有人被提及 / 已被接受」的反馈：没人被 @ 的反馈没有任务可言。
            # 子查询单独 FROM post_mentions，必须只 correlate posts，否则条件会落到外连接那一行。
            mentioned = (
                select(PostMention.post_id)
                .where(PostMention.post_id == Post.id)
                .correlate(Post)
                .exists()
            )
            stmt = stmt.where(or_(mentioned, PostTask.post_id.is_not(None)))
        if statuses is not None:
            stmt = stmt.where(Post.status.in_(list(statuses)))
        if task_state == "pending":
            stmt = stmt.where(PostTask.post_id.is_(None))
        elif task_state == "active":
            stmt = stmt.where(
                PostTask.post_id.is_not(None), PostTask.completed_at.is_(None)
            )
        elif task_state == "done":
            stmt = stmt.where(PostTask.completed_at.is_not(None))
        if board_slug is not None:
            stmt = stmt.where(Board.slug == board_slug)
        if cursor is not None:
            stmt = stmt.where(
                tuple_(Post.created_at, Post.id) < tuple_(cursor.created_at, cursor.id)
            )
        stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit)
        rows = await self.session.execute(stmt)
        return [
            (post, slug, name, task, mentioned_at)
            for post, slug, name, task, mentioned_at in rows.all()
        ]
