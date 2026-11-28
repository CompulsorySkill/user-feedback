"""管理员任务面板：列出反馈与其任务进度（默认只看与我相关的未关闭反馈）。"""

from __future__ import annotations

from app.core.pagination import decode_cursor, encode_cursor
from app.repositories.post_mentions import PostMentionRepository, TaskScope
from app.schemas.admin_task import AdminTaskItem, TaskState
from app.schemas.common import Page
from app.schemas.post import PostStatus

# 默认只看未关闭的反馈；`include_closed` 打开后不限状态。
UNCLOSED_STATUSES: tuple[PostStatus, ...] = (
    "open",
    "planned",
    "in_progress",
    "completed",
)


class AdminTaskService:
    def __init__(self, mentions: PostMentionRepository) -> None:
        self.mentions = mentions

    async def list_page(
        self,
        *,
        viewer_id: int,
        limit: int,
        scope: TaskScope = "mine",
        cursor_raw: str | None = None,
        task_state: TaskState | None = None,
        board_slug: str | None = None,
        include_closed: bool = False,
    ) -> Page[AdminTaskItem]:
        cursor = decode_cursor(cursor_raw)
        rows = await self.mentions.list_tasks(
            viewer_id,
            limit=limit + 1,
            scope=scope,
            statuses=None if include_closed else UNCLOSED_STATUSES,
            task_state=task_state,
            board_slug=board_slug,
            cursor=cursor,
        )
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = (
            encode_cursor(rows[-1][0].created_at, rows[-1][0].id)
            if has_more and rows
            else None
        )
        return Page(
            items=[
                AdminTaskItem(
                    post_id=post.id,
                    title=post.title,
                    board_slug=slug,
                    board_name=name,
                    status=post.status,
                    mentioned_at=mentioned_at,
                    task_state=(
                        "pending"
                        if task is None
                        else ("active" if task.completed_at is None else "done")
                    ),
                    assignee_name=task.assignee_name if task is not None else None,
                    accepted_at=task.accepted_at if task is not None else None,
                    completed_at=task.completed_at if task is not None else None,
                )
                for post, slug, name, task, mentioned_at in rows
            ],
            next_cursor=next_cursor,
        )
