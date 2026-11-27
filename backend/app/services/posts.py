"""反馈帖业务规则：读路径、创建、状态机与编辑权限。"""

from __future__ import annotations

import hmac
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppException
from app.core.identity import (
    AnonymousIdentity,
    AuthenticatedUser,
    Identity,
)
from app.core.pagination import (
    decode_cursor,
    decode_top_cursor,
    encode_cursor,
    encode_top_cursor,
)
from app.core.rate_limit import enforce_rate_limit
from app.models import Post, Tag
from app.repositories.boards import BoardRepository
from app.repositories.comments import CommentRepository
from app.repositories.post_timeline import PostTimelineRepository
from app.repositories.posts import PostRepository
from app.repositories.tags import TagRepository
from app.repositories.uploads import UploadRepository
from app.repositories.users import UserRepository
from app.schemas.board import BoardRef
from app.schemas.common import Page
from app.schemas.post import (
    AuthorFacet,
    ClientEnvironment,
    PostCreateRequest,
    PostDetail,
    PostNeighbor,
    PostReference,
    PostSummary,
    PostTaskInfo,
    PostTimelineEvent,
    PostUpdateRequest,
)
from app.services.board_access import (
    board_capabilities,
    ensure_board_allows,
    ensure_board_viewable,
    ensure_post_viewable,
    identity_role,
)
from app.services.mentions import MentionService
from app.services.rich_text import (
    collect_media_keys,
    referenced_post_ids,
    validate_rich_text,
)
from app.services.tags import TagService, normalize_tag_filter, to_ref

# 反馈中允许的媒体节点 -> Upload purpose
POST_MEDIA_PURPOSES: dict[str, tuple[str, ...]] = {
    "image": ("post_image",),
    "video": ("post_video",),
}


def _actor_name(user) -> str:
    return user.display_name or user.email


def _editor_name(identity: Identity, post: Post) -> str:
    """时间线展示名快照：登录用户用显示名，匿名作者用昵称，都没有则「匿名用户」。"""
    if isinstance(identity, AuthenticatedUser):
        return _actor_name(identity.user)
    return post.anonymous_name or "匿名用户"


def _is_post_owner(post: Post, viewer: Identity) -> bool:
    """编辑权限的身份层：管理员、登录作者，或持有该匿名帖 token 的访客。

    匿名 cookie 是 HMAC 签名 + httpOnly，且登录时由 merge_anonymous_identity
    把 anonymous_token 换成 author_id，因此只对「仍是匿名帖」的历史记录生效。
    """
    if isinstance(viewer, AuthenticatedUser):
        return viewer.is_admin or post.author_id == viewer.user.id
    if isinstance(viewer, AnonymousIdentity):
        return (
            post.author_id is None
            and post.anonymous_token is not None
            and hmac.compare_digest(post.anonymous_token, viewer.token)
        )
    return False


def _can_edit(post: Post, viewer: Identity) -> bool:
    """镜像 update() 的放行结果：身份命中，且管理员或未被 close 冻结。"""
    if not _is_post_owner(post, viewer):
        return False
    return (isinstance(viewer, AuthenticatedUser) and viewer.is_admin) or (
        post.status != "closed"
    )


def _can_close(post: Post, viewer: Identity) -> bool:
    """作者专有的单向关闭权：登录作者本人，且尚未关闭。"""
    return (
        isinstance(viewer, AuthenticatedUser)
        and post.author_id == viewer.user.id
        and post.status != "closed"
    )


def _visible_contact(post: Post, viewer: Identity) -> str | None:
    """联系方式的可读范围恰好等于「作者本人或管理员」，与 closed 无关。"""
    return post.contact if _is_post_owner(post, viewer) else None


def _summary(
    post,
    board_slug: str,
    board_name: str,
    author_name: str | None,
    tags: list[Tag] | None = None,
) -> PostSummary:
    return PostSummary(
        id=post.id,
        board_slug=board_slug,
        board_name=board_name,
        title=post.title,
        excerpt=post.excerpt,
        status=post.status,
        vote_count=post.vote_count,
        comment_count=post.comment_count,
        author_name=author_name,
        anonymous_name=post.anonymous_name,
        is_anonymous=post.author_id is None,
        created_at=post.created_at,
        updated_at=post.updated_at,
        tags=[to_ref(tag) for tag in tags or []],
    )


class PostService:
    def __init__(
        self,
        session: AsyncSession,
        posts: PostRepository,
        boards: BoardRepository,
        uploads: UploadRepository,
        tags: TagRepository,
        timeline: PostTimelineRepository,
        comments: CommentRepository,
        users: UserRepository,
        mentions: MentionService,
    ) -> None:
        self.session = session
        self.posts = posts
        self.boards = boards
        self.uploads = uploads
        self.tags = tags
        self.timeline = timeline
        self.comments = comments
        self.users = users
        self.mentions = mentions
        self.tag_service = TagService(session, tags)

    async def _task_mentioned_user_ids(self, post_id: uuid.UUID) -> set[int]:
        ids = await self.mentions.user_ids(post_id)
        if not ids:
            return set()
        # 编辑器只允许 @ 管理员；任务权限也只认管理员 mention，防止伪造 self-mention 提权。
        # 系统管理员由 ADMIN_EMAILS 派生、不落库，因此名单要带上 env 邮箱。
        return ids & await self.users.list_admin_ids(
            system_admin_emails=settings.admin_email_set
        )

    async def _paginate(
        self,
        fetch,
        *,
        limit: int,
        cursor_raw: str | None,
        sort: str,
    ) -> Page[PostSummary]:
        if sort == "top":
            top_cursor = decode_top_cursor(cursor_raw)
            rows = await fetch(limit + 1, "top", top_cursor=top_cursor)
            has_more = len(rows) > limit
            rows = rows[:limit]
            next_cursor = (
                encode_top_cursor(rows[-1][0].vote_count, rows[-1][0].id)
                if has_more and rows
                else None
            )
        else:
            cursor = decode_cursor(cursor_raw)
            rows = await fetch(limit + 1, "recent", cursor=cursor)
            has_more = len(rows) > limit
            rows = rows[:limit]
            next_cursor = (
                encode_cursor(rows[-1][0].created_at, rows[-1][0].id)
                if has_more and rows
                else None
            )

        tag_map = await self.tags.for_posts([row[0].id for row in rows])
        items = [
            _summary(
                post,
                board_slug,
                board_name,
                name,
                tag_map.get(post.id, []),
            )
            for post, board_slug, board_name, name in rows
        ]
        return Page(items=items, next_cursor=next_cursor)

    async def list_for_board(
        self,
        slug: str,
        *,
        limit: int,
        cursor_raw: str | None,
        identity: Identity = None,
        status: list[str] | None = None,
        author: str | None = None,
        sort: str = "recent",
        query: str | None = None,
        tags: list[str] | None = None,
    ) -> Page[PostSummary]:
        board = await self.boards.get_by_slug(slug)
        if board is None:
            raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")
        ensure_board_viewable(board, identity)
        tag_normalized = normalize_tag_filter(tags)
        role = identity_role(identity)

        async def fetch(size: int, order: str, **kwargs):
            return await self.posts.list_by_board(
                board.id,
                limit=size,
                sort=order,
                statuses=status,
                author=author,
                query=query,
                tag_normalized=tag_normalized,
                role=role,
                **kwargs,
            )

        return await self._paginate(
            fetch, limit=limit, cursor_raw=cursor_raw, sort=sort
        )

    async def list_all(
        self,
        *,
        limit: int,
        cursor_raw: str | None,
        identity: Identity = None,
        status: list[str] | None = None,
        author: str | None = None,
        sort: str = "recent",
        query: str | None = None,
        board_slug: str | None = None,
        tags: list[str] | None = None,
    ) -> Page[PostSummary]:
        """全部可查看看板的反馈汇总。"""
        if board_slug:
            board = await self.boards.get_by_slug(board_slug)
            if board is None:
                raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")
            ensure_board_viewable(board, identity)
        tag_normalized = normalize_tag_filter(tags)
        role = identity_role(identity)

        async def fetch(size: int, order: str, **kwargs):
            return await self.posts.list_all(
                limit=size,
                sort=order,
                statuses=status,
                author=author,
                query=query,
                board_slug=board_slug,
                tag_normalized=tag_normalized,
                role=role,
                **kwargs,
            )

        return await self._paginate(
            fetch, limit=limit, cursor_raw=cursor_raw, sort=sort
        )

    async def list_authors(
        self, *, board_slug: str | None = None, identity: Identity = None
    ) -> list[AuthorFacet]:
        rows = await self.posts.author_facets(
            board_slug=board_slug, role=identity_role(identity)
        )
        return [AuthorFacet(name=name, post_count=count) for name, count in rows]

    async def recent(
        self, *, limit: int = 8, identity: Identity = None
    ) -> list[PostSummary]:
        """首页用：跨看板最新几条，不做分页也不接筛选。"""
        rows = await self.posts.list_all(
            limit=limit, sort="recent", role=identity_role(identity)
        )
        tag_map = await self.tags.for_posts([post.id for post, *_ in rows])
        return [
            _summary(post, slug, name, author_name, tag_map.get(post.id, []))
            for post, slug, name, author_name in rows
        ]

    async def get(self, post_id: uuid.UUID, viewer: Identity = None) -> PostDetail:
        row = await self.posts.get_with_board(post_id)
        if row is None:
            raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")

        post, board, author_name = row
        ensure_post_viewable(board, viewer)
        viewer_id = viewer.user.id if isinstance(viewer, AuthenticatedUser) else None
        boards_caps = board_capabilities(board, identity_role(viewer))
        events = await self.timeline.list_events(post.id)
        task = await self.timeline.get_task(post.id)
        mentioned_ids = await self._task_mentioned_user_ids(post.id)
        tag_map = await self.tags.for_posts([post.id])
        previous, following = await self.posts.neighbors(post)
        ref_ids = referenced_post_ids(post.content)
        ref_titles = await self.posts.titles_for_ids(ref_ids, identity_role(viewer))
        return PostDetail(
            **_summary(
                post,
                board.slug,
                board.name,
                author_name,
                tag_map.get(post.id, []),
            ).model_dump(),
            board=BoardRef(id=board.id, slug=board.slug, name=board.name),
            content=post.content,
            environment=(
                ClientEnvironment(**post.client_env) if post.client_env else None
            ),
            contact=_visible_contact(post, viewer),
            can_edit=_can_edit(post, viewer),
            can_close=_can_close(post, viewer),
            can_act=boards_caps["act"],
            timeline=[
                PostTimelineEvent(
                    id=event.id,
                    event_type=event.event_type,
                    from_status=event.from_status,
                    to_status=event.to_status,
                    actor_name=event.actor_name,
                    created_at=event.created_at,
                )
                for event in events
            ],
            task=(
                PostTaskInfo(
                    assignee_id=task.assignee_id,
                    assignee_name=task.assignee_name,
                    accepted_at=task.accepted_at,
                    completed_at=task.completed_at,
                )
                if task is not None
                else None
            ),
            can_accept_task=(
                viewer_id is not None
                and viewer_id in mentioned_ids
                and task is None
                and post.status not in {"closed", "completed"}
            ),
            can_complete_task=(
                viewer_id is not None
                and task is not None
                and task.assignee_id == viewer_id
                and task.completed_at is None
                and post.status != "closed"
            ),
            previous=[
                PostNeighbor(id=row[0], title=row[1], created_at=row[2])
                for row in previous
            ],
            next=[
                PostNeighbor(id=row[0], title=row[1], created_at=row[2])
                for row in following
            ],
            references=[
                PostReference(id=post_id, title=ref_titles[post_id])
                for post_id in ref_ids
                if post_id in ref_titles
            ],
        )

    async def create(
        self,
        slug: str,
        payload: PostCreateRequest,
        identity: Identity,
    ) -> PostDetail:
        if identity is None:
            raise AppException(403, code="IDENTITY_REQUIRED", detail="缺少身份")
        board = await self.boards.get_by_slug(slug)
        if board is None:
            raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")

        authenticated = isinstance(identity, AuthenticatedUser)
        ensure_board_allows(board, "act", identity)

        await enforce_rate_limit(self.session, identity_key=identity.key, action="post")
        excerpt = await validate_rich_text(
            payload.content,
            identity_keys=[identity.key],
            allowed_purposes=POST_MEDIA_PURPOSES,
            uploads=self.uploads,
        )
        tag_ids = await self.tag_service.resolve_tag_ids(payload.tags, identity)

        post = Post(
            board_id=board.id,
            title=payload.title,
            content=payload.content,
            excerpt=excerpt,
            status="open",
            author_id=identity.user.id if authenticated else None,
            anonymous_token=(
                identity.token if isinstance(identity, AnonymousIdentity) else None
            ),
            anonymous_name=None if authenticated else payload.anonymous_name,
            contact=payload.contact,
            client_env=(
                payload.environment.model_dump(exclude_none=True)
                if payload.environment is not None
                else None
            ),
        )
        self.session.add(post)
        await self.session.flush()
        self.timeline.add_event(
            post_id=post.id,
            event_type="created",
            actor_id=identity.user.id if authenticated else None,
            actor_name=_editor_name(identity, post),
            to_status="open",
            created_at=post.created_at,
        )
        await self.mentions.sync(post.id, post.content)
        if tag_ids:
            await self.tags.replace_for_post(post.id, tag_ids)
        await self.session.commit()

        return await self.get(post.id, identity)

    async def change_status(
        self, post_id: uuid.UUID, target: str, identity: Identity
    ) -> PostDetail:
        row = await self.posts.get_with_board(post_id)
        if row is None:
            raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")
        post, _board, _author = row
        previous_status = post.status

        if isinstance(identity, AuthenticatedUser):
            if identity.is_admin:
                post.status = target
            elif post.author_id == identity.user.id:
                # 作者仅可单向关闭，关闭后不能自行重开。
                if target != "closed" or post.status == "closed":
                    raise AppException(
                        403, code="STATUS_FORBIDDEN", detail="无权变更该状态"
                    )
                post.status = "closed"
            else:
                raise AppException(
                    403, code="STATUS_FORBIDDEN", detail="无权变更该状态"
                )
        else:
            # 匿名 Post 无作者身份，匿名 cookie 不作为授权依据。
            raise AppException(403, code="STATUS_FORBIDDEN", detail="无权变更该状态")

        if post.status != previous_status:
            self.timeline.add_event(
                post_id=post.id,
                event_type="status_changed",
                actor_id=identity.user.id,
                actor_name=_actor_name(identity.user),
                from_status=previous_status,
                to_status=post.status,
            )
            if post.status == "completed":
                task = await self.timeline.get_task(post.id)
                if task is not None and task.completed_at is None:
                    task.completed_at = datetime.now(UTC)

        await self.session.commit()
        return await self.get(post_id, identity)

    async def accept_task(self, post_id: uuid.UUID, identity: Identity) -> PostDetail:
        row = await self.posts.get_with_board(post_id)
        if row is None:
            raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")
        post = row[0]
        if not isinstance(identity, AuthenticatedUser):
            raise AppException(403, code="IDENTITY_REQUIRED", detail="请先登录")
        user = identity.user
        if user.id not in await self._task_mentioned_user_ids(post.id):
            raise AppException(
                403, code="TASK_NOT_ASSIGNED", detail="只有被提及的用户可以接受任务"
            )

        task = await self.timeline.get_task(post.id)
        if task is not None:
            if task.assignee_id != user.id:
                raise AppException(
                    409, code="TASK_ALREADY_ACCEPTED", detail="任务已被其他用户接受"
                )
            if task.completed_at is not None:
                raise AppException(409, code="TASK_COMPLETED", detail="任务已完成")
            return await self.get(post_id, identity)
        if post.status in {"closed", "completed"}:
            raise AppException(
                409, code="TASK_NOT_AVAILABLE", detail="当前状态不能接受任务"
            )

        now = datetime.now(UTC)
        previous_status = post.status
        if post.status in {"open", "planned"}:
            post.status = "in_progress"
        self.timeline.add_task(
            post_id=post.id,
            assignee_id=user.id,
            assignee_name=_actor_name(user),
            accepted_at=now,
        )
        self.timeline.add_event(
            post_id=post.id,
            event_type="task_accepted",
            actor_id=user.id,
            actor_name=_actor_name(user),
            from_status=previous_status,
            to_status=post.status,
        )
        await self.session.commit()
        return await self.get(post_id, identity)

    async def complete_task(self, post_id: uuid.UUID, identity: Identity) -> PostDetail:
        row = await self.posts.get_with_board(post_id)
        if row is None:
            raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")
        post = row[0]
        if not isinstance(identity, AuthenticatedUser):
            raise AppException(403, code="IDENTITY_REQUIRED", detail="请先登录")
        user = identity.user
        task = await self.timeline.get_task(post.id)
        if task is None or task.assignee_id != user.id:
            raise AppException(
                403, code="TASK_NOT_ASSIGNED", detail="只有任务接受者可以完成任务"
            )
        if task.completed_at is not None:
            return await self.get(post_id, identity)
        if post.status == "closed":
            raise AppException(409, code="TASK_CLOSED", detail="反馈已关闭")

        previous_status = post.status
        post.status = "completed"
        task.completed_at = datetime.now(UTC)
        self.timeline.add_event(
            post_id=post.id,
            event_type="task_completed",
            actor_id=user.id,
            actor_name=_actor_name(user),
            from_status=previous_status,
            to_status="completed",
        )
        await self.session.commit()
        return await self.get(post_id, identity)

    async def delete(self, post_id: uuid.UUID) -> str:
        """管理员删除反馈；评论 / 投票 / 标签关联由数据库级联清理。"""
        row = await self.posts.get_with_board(post_id)
        if row is None:
            raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")
        post = row[0]
        title = post.title
        await self.posts.delete_with_content(post)
        await self.session.commit()
        return title

    async def update(
        self,
        post_id: uuid.UUID,
        payload: PostUpdateRequest,
        identity: Identity,
    ) -> PostDetail:
        row = await self.posts.get_with_board(post_id)
        if row is None:
            raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")
        post, _board, _author = row

        if not _is_post_owner(post, identity):
            raise AppException(403, code="POST_EDIT_FORBIDDEN", detail="无权编辑该反馈")
        if not _can_edit(post, identity):
            # 身份已命中，这里只剩「非管理员碰上 closed」一种情况。
            raise AppException(403, code="POST_CLOSED", detail="已关闭的反馈不能编辑")
        # 迁移看板会改变可见范围与看板统计，匿名作者只能改内容。
        if payload.board_slug is not None and not isinstance(
            identity, AuthenticatedUser
        ):
            raise AppException(
                403,
                code="POST_BOARD_MOVE_FORBIDDEN",
                detail="匿名发布的反馈不能迁移看板，请登录后再改",
            )

        await enforce_rate_limit(
            self.session, identity_key=identity.key, action="post_edit"
        )

        changed = False
        if payload.board_slug is not None:
            board = await self.boards.get_by_slug(payload.board_slug)
            if board is None:
                raise AppException(
                    404, code="BOARD_NOT_FOUND", detail="看板不存在或未公开"
                )
            if board.id != post.board_id:
                post.board_id = board.id
                changed = True
        if payload.title is not None and payload.title != post.title:
            post.title = payload.title
            changed = True
        if payload.content is not None and payload.content != post.content:
            previous_media = collect_media_keys(post.content)
            post.content = payload.content
            post.excerpt = await validate_rich_text(
                payload.content,
                identity_keys=[identity.key],
                allowed_object_keys=previous_media,
                allowed_purposes=POST_MEDIA_PURPOSES,
                uploads=self.uploads,
            )
            await self.mentions.sync(post.id, post.content)
            changed = True
        if payload.tags is not None:
            tag_ids = await self.tag_service.resolve_tag_ids(payload.tags, identity)
            existing_ids = {
                tag.id
                for tag in (await self.tags.for_posts([post.id])).get(post.id, [])
            }
            if existing_ids != set(tag_ids):
                await self.tags.replace_for_post(post.id, tag_ids)
                changed = True
        # 空串表示清空；省略或 null 表示不改。
        if payload.contact is not None and payload.contact != (post.contact or ""):
            post.contact = payload.contact or None
            changed = True

        # 一次成功且确有变化的编辑只记一条事件；审计日志各自独立记录。
        if changed:
            self.timeline.add_event(
                post_id=post.id,
                event_type="edited",
                actor_id=(
                    identity.user.id
                    if isinstance(identity, AuthenticatedUser)
                    else None
                ),
                actor_name=_editor_name(identity, post),
            )
        await self.session.commit()
        return await self.get(post_id, identity)
