"""反馈帖数据访问（keyset 分页：最近 / 最热）。"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Literal

from sqlalchemy import Select, and_, delete, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Cursor, TopCursor
from app.models import Board, Comment, Post, PostTag, Tag, User, Vote
from app.repositories.visibility import board_view_condition

PostSort = Literal["recent", "top"]

PostRow = tuple[Post, str, str, str | None]

# 分类筛选用 "unclassified" 作旦表示「还没人看过」（category IS NULL）。
UNCLASSIFIED = "unclassified"


def _category_condition(categories: Sequence[str]):
    """分类筛选：多个值之间 OR，`unclassified` 翻成 `category IS NULL`。"""
    wanted = list(categories)
    named = [value for value in wanted if value != UNCLASSIFIED]
    clauses = []
    if named:
        clauses.append(Post.category.in_(named))
    if UNCLASSIFIED in wanted:
        clauses.append(Post.category.is_(None))
    return or_(*clauses)


class PostRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base(self) -> Select[tuple[Post, str, str, str | None]]:
        return (
            select(Post, Board.slug, Board.name, User.display_name)
            .join(Board, Board.id == Post.board_id)
            .outerjoin(User, User.id == Post.author_id)
        )

    async def _list(
        self,
        *,
        board_id: int | None = None,
        board_slug: str | None = None,
        limit: int,
        sort: PostSort = "recent",
        categories: Sequence[str] | None = None,
        author: str | None = None,
        query: str | None = None,
        tag_normalized: Sequence[str] | None = None,
        cursor: Cursor | None = None,
        top_cursor: TopCursor | None = None,
        role: str | None = None,
    ) -> list[PostRow]:
        stmt = self._base()
        condition = board_view_condition(role)
        if condition is not None:
            stmt = stmt.where(condition)
        if board_id is not None:
            stmt = stmt.where(Post.board_id == board_id)
        if board_slug is not None:
            stmt = stmt.where(Board.slug == board_slug)
        if categories:
            stmt = stmt.where(_category_condition(categories))
        if author:
            stmt = stmt.where(
                or_(User.display_name == author, Post.anonymous_name == author)
            )
        if query:
            escaped = (
                query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            stmt = stmt.where(
                or_(
                    Post.title.ilike(pattern, escape="\\"),
                    Post.excerpt.ilike(pattern, escape="\\"),
                )
            )
        if tag_normalized:
            tagged_posts = (
                select(PostTag.post_id)
                .join(Tag, Tag.id == PostTag.tag_id)
                .where(Tag.normalized.in_(list(tag_normalized)))
            )
            stmt = stmt.where(Post.id.in_(tagged_posts))

        if sort == "top":
            if top_cursor is not None:
                stmt = stmt.where(
                    or_(
                        Post.vote_count < top_cursor.vote_count,
                        and_(
                            Post.vote_count == top_cursor.vote_count,
                            Post.id < top_cursor.id,
                        ),
                    )
                )
            stmt = stmt.order_by(Post.vote_count.desc(), Post.id.desc())
        else:
            if cursor is not None:
                stmt = stmt.where(
                    tuple_(Post.created_at, Post.id)
                    < tuple_(cursor.created_at, cursor.id)
                )
            stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc())

        stmt = stmt.limit(limit)
        rows = await self.session.execute(stmt)
        return [
            (post, slug, name, author_name)
            for post, slug, name, author_name in rows.all()
        ]

    async def list_by_board(
        self,
        board_id: int,
        *,
        limit: int,
        sort: PostSort = "recent",
        categories: Sequence[str] | None = None,
        author: str | None = None,
        query: str | None = None,
        tag_normalized: Sequence[str] | None = None,
        cursor: Cursor | None = None,
        top_cursor: TopCursor | None = None,
        role: str | None = None,
    ) -> list[PostRow]:
        return await self._list(
            board_id=board_id,
            role=role,
            limit=limit,
            sort=sort,
            categories=categories,
            author=author,
            query=query,
            tag_normalized=tag_normalized,
            cursor=cursor,
            top_cursor=top_cursor,
        )

    async def list_all(
        self,
        *,
        limit: int,
        sort: PostSort = "recent",
        categories: Sequence[str] | None = None,
        author: str | None = None,
        query: str | None = None,
        board_slug: str | None = None,
        tag_normalized: Sequence[str] | None = None,
        cursor: Cursor | None = None,
        top_cursor: TopCursor | None = None,
        role: str | None = None,
    ) -> list[PostRow]:
        """全部可查看看板的反馈汇总；可按看板与标签筛选。"""
        return await self._list(
            board_slug=board_slug,
            role=role,
            limit=limit,
            sort=sort,
            categories=categories,
            author=author,
            query=query,
            tag_normalized=tag_normalized,
            cursor=cursor,
            top_cursor=top_cursor,
        )

    async def author_facets(
        self, *, board_slug: str | None = None, role: str | None = None
    ) -> list[tuple[str, int]]:
        """筛选器候选：登录作者显示名与匿名昵称合并计数。"""
        name = func.coalesce(User.display_name, Post.anonymous_name)
        stmt = (
            select(name, func.count())
            .select_from(Post)
            .join(Board, Board.id == Post.board_id)
            .outerjoin(User, User.id == Post.author_id)
            .where(name.is_not(None))
            .group_by(name)
            .order_by(func.count().desc(), name)
        )
        if board_slug:
            stmt = stmt.where(Board.slug == board_slug)
        condition = board_view_condition(role)
        if condition is not None:
            stmt = stmt.where(condition)
        return [(row[0], row[1]) for row in (await self.session.execute(stmt)).all()]

    async def get_with_board(
        self, post_id: uuid.UUID
    ) -> tuple[Post, Board, str | None] | None:
        stmt = (
            select(Post, Board, User.display_name)
            .join(Board, Board.id == Post.board_id)
            .outerjoin(User, User.id == Post.author_id)
            .where(Post.id == post_id)
        )
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return None
        post, board, author_name = row
        return post, board, author_name

    async def titles_for_ids(
        self, ids: Sequence[uuid.UUID], role: str | None = None
    ) -> dict[uuid.UUID, str]:
        """引用列表用：只返回仍存在且可见的反馈标题。"""
        if not ids:
            return {}
        stmt = (
            select(Post.id, Post.title)
            .join(Board, Board.id == Post.board_id)
            .where(Post.id.in_(ids))
        )
        condition = board_view_condition(role)
        if condition is not None:
            stmt = stmt.where(condition)
        return {row[0]: row[1] for row in (await self.session.execute(stmt)).all()}

    async def neighbors(
        self,
        post: Post,
        *,
        limit: int = 5,
        board_slug: str | None = None,
        role: str | None = None,
    ) -> tuple[list[tuple], list[tuple]]:
        """当前反馈前后的一段窗口：两侧各至多 limit 条，总量不超过 2*limit。

        某侧不够时从另一侧补齐（比如页面停在最新一条时，前面能拉满 2*limit）。
        先按 2*limit 各取一段再裁剪，补齐不用再查一次。
        """
        key = tuple_(Post.created_at, Post.id)
        current = (post.created_at, post.id)
        window = limit * 2

        async def fetch(after: bool) -> list[tuple]:
            stmt = (
                select(Post.id, Post.title, Post.created_at)
                .join(Board, Board.id == Post.board_id)
                .where(
                    Post.id != post.id,
                    key > current if after else key < current,
                )
            )
            if board_slug is not None:
                stmt = stmt.where(Board.slug == board_slug)
            condition = board_view_condition(role)
            if condition is not None:
                stmt = stmt.where(condition)
            order = (
                (Post.created_at, Post.id)
                if after
                else (Post.created_at.desc(), Post.id.desc())
            )
            return list(
                (await self.session.execute(stmt.order_by(*order).limit(window))).all()
            )

        # 两侧都按「离当前最近」排序：较早侧倒序取回，展示时要翻回正序。
        before = await fetch(False)
        after = await fetch(True)
        take_before = min(len(before), limit)
        take_after = min(len(after), limit)
        spare = window - take_before - take_after
        if spare > 0:
            extra = min(spare, len(before) - take_before)
            take_before += extra
            spare -= extra
        if spare > 0:
            take_after += min(spare, len(after) - take_after)
        return list(reversed(before[:take_before])), after[:take_after]

    async def delete_with_content(self, post: Post) -> None:
        """显式级联删除，不依赖数据库 FK 开关（测试与服务端连接行为一致）。"""
        await self.session.execute(delete(Vote).where(Vote.post_id == post.id))
        await self.session.execute(delete(Comment).where(Comment.post_id == post.id))
        await self.session.execute(delete(PostTag).where(PostTag.post_id == post.id))
        await self.session.delete(post)
