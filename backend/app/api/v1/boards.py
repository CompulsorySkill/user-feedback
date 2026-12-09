"""看板、看板内反馈列表与发帖。"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi import status as http_status

from app.api.deps import (
    BoardServiceDep,
    IdentityDep,
    PostServiceDep,
    resolve_write_identity,
)
from app.schemas.board import BoardSummary
from app.schemas.common import Page
from app.schemas.post import PostCreateRequest, PostDetail, PostSummary

router = APIRouter(prefix="/boards", tags=["boards"])

LimitQuery = Annotated[int, Query(ge=1, le=100, description="每页条数")]
CursorQuery = Annotated[str | None, Query(description="上一页返回的 next_cursor")]
StatusQuery = Annotated[
    list[
        Literal[
            "backlog",
            "planned",
            "started",
            "completed",
            "not_planned",
            "duplicate",
            "unclassified",
        ]
    ]
    | None,
    Query(
        description="按分类筛选，可重复传参 category=；unclassified = 未分类；多个为 OR"
    ),
]
SortQuery = Annotated[
    str,
    Query(pattern="^(recent|top)$", description="recent=最近，top=最热（投票最多）"),
]
AuthorQuery = Annotated[
    str | None,
    Query(min_length=1, max_length=120, description="按作者显示名或匿名昵称筛选"),
]
SearchQuery = Annotated[
    str | None,
    Query(min_length=1, max_length=100, description="按标题与摘要模糊搜索"),
]
TagQuery = Annotated[
    list[str] | None,
    Query(description="按标签筛选，可重复传参 tag=；多个标签为 OR，最多 5 个"),
]


@router.get("", response_model=list[BoardSummary], summary="看板列表")
async def list_boards(
    service: BoardServiceDep, identity: IdentityDep
) -> list[BoardSummary]:
    return await service.list(identity)


@router.get("/{slug}", response_model=BoardSummary, summary="看板详情")
async def get_board(
    slug: str, service: BoardServiceDep, identity: IdentityDep
) -> BoardSummary:
    return await service.get_by_slug(slug, identity)


@router.get(
    "/{slug}/posts",
    response_model=Page[PostSummary],
    summary="看板内反馈列表（keyset 分页）",
)
async def list_board_posts(
    slug: str,
    service: PostServiceDep,
    identity: IdentityDep,
    limit: LimitQuery = 20,
    cursor: CursorQuery = None,
    category: StatusQuery = None,
    sort: SortQuery = "recent",
    q: SearchQuery = None,
    tag: TagQuery = None,
    author: AuthorQuery = None,
) -> Page[PostSummary]:
    return await service.list_for_board(
        slug,
        identity=identity,
        limit=limit,
        cursor_raw=cursor,
        categories=category,
        author=author,
        sort=sort,
        query=q,
        tags=tag,
    )


@router.post(
    "/{slug}/posts",
    response_model=PostDetail,
    status_code=http_status.HTTP_201_CREATED,
    summary="发布反馈（匿名或登录）",
)
async def create_post(
    slug: str,
    payload: PostCreateRequest,
    request: Request,
    response: Response,
    identity: IdentityDep,
    service: PostServiceDep,
) -> PostDetail:
    actor = resolve_write_identity(identity, request, response)
    return await service.create(slug, payload, actor)
