"""看板业务规则：读 + 管理员增删改。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppException
from app.core.identity import Identity
from app.models import Board
from app.models.board import BOARD_CAPABILITIES, DEFAULT_BOARD_PERMISSIONS
from app.repositories.boards import BoardRepository
from app.schemas.board import (
    BoardCreateRequest,
    BoardPermissions,
    BoardSummary,
    BoardUpdateRequest,
)
from app.services.board_access import (
    board_capabilities,
    ensure_board_viewable,
    identity_role,
    required_role,
    validate_permissions,
)


def _summary(board: Board, post_count: int, role: str | None) -> BoardSummary:
    capabilities = board_capabilities(board, role)
    return BoardSummary(
        id=board.id,
        slug=board.slug,
        name=board.name,
        description=board.description,
        permissions=BoardPermissions(
            **{
                capability: required_role(board, capability)
                for capability in BOARD_CAPABILITIES
            }  # type: ignore[arg-type]
        ),
        can_view=capabilities["view"],
        can_act=capabilities["act"],
        post_count=post_count,
        created_at=board.created_at,
    )


class BoardService:
    def __init__(self, session: AsyncSession, boards: BoardRepository) -> None:
        self.session = session
        self.boards = boards

    async def list(self, identity: Identity) -> list[BoardSummary]:
        role = identity_role(identity)
        rows = await self.boards.list_with_counts(role)
        return [_summary(board, post_count, role) for board, post_count in rows]

    async def get_by_slug(self, slug: str, identity: Identity) -> BoardSummary:
        board = await self.boards.get_by_slug(slug)
        if board is None:
            raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")
        ensure_board_viewable(board, identity)

        post_count = await self.boards.count_posts(board.id)
        return _summary(board, post_count, identity_role(identity))

    async def create(self, payload: BoardCreateRequest) -> BoardSummary:
        if await self.boards.get_by_slug(payload.slug) is not None:
            raise AppException(
                409, code="BOARD_SLUG_TAKEN", detail="该看板标识已被占用"
            )

        board = Board(
            slug=payload.slug,
            name=payload.name,
            description=payload.description,
            permissions=payload.permissions.model_dump(),
        )
        self.boards.add(board)
        await self.session.commit()
        await self.session.refresh(board)
        return _summary(board, 0, "admin")

    async def update(self, board_id: int, payload: BoardUpdateRequest) -> BoardSummary:
        board = await self.boards.get_by_id(board_id)
        if board is None:
            raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")

        if payload.slug is not None and payload.slug != board.slug:
            existing = await self.boards.get_by_slug(payload.slug)
            if existing is not None:
                raise AppException(
                    409, code="BOARD_SLUG_TAKEN", detail="该看板标识已被占用"
                )
            board.slug = payload.slug
        if payload.name is not None:
            board.name = payload.name
        if "description" in payload.model_fields_set:
            board.description = payload.description
        if payload.permissions is not None:
            # 合并而不是替换：只改传入的能力，其余保持原阈值。
            merged = dict(board.permissions or DEFAULT_BOARD_PERMISSIONS)
            merged.update(payload.permissions.model_dump(exclude_none=True))
            # 单键 PATCH 可能凑出非法组合（只看得到却允许参与），合并后再校验。
            validate_permissions(merged)
            board.permissions = merged

        await self.session.commit()
        post_count = await self.boards.count_posts(board.id)
        return _summary(board, post_count, "admin")

    async def delete(self, board_id: int, *, force: bool = False) -> None:
        board = await self.boards.get_by_id(board_id)
        if board is None:
            raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")

        post_count = await self.boards.count_posts(board.id)
        if post_count > 0 and not force:
            raise AppException(
                409,
                code="BOARD_NOT_EMPTY",
                detail=(
                    f"看板下仍有 {post_count} 条反馈；确认级联删除请带 force=true 重试"
                ),
            )
        await self.boards.delete_with_content(board)
        await self.session.commit()
