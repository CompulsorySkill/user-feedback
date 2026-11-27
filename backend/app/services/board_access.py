"""看板能力判定：身份 → 角色等级 → 与看板阈值比较。

只有这一个真源：发布 / 投票 / 评论的放行与前端能力位都走这里，
避免「接口放开了、按钮没跟上」这类漂移。
"""

from __future__ import annotations

from typing import Literal

from app.core.errors import AppException
from app.core.identity import AuthenticatedUser, Identity
from app.models.board import BOARD_CAPABILITIES, ROLE_LEVEL, Board

BoardCapability = Literal["post", "vote", "comment"]

# 能力 → 被拒时的错误码（按查看者身份区分匿名 / 登录用户）。
_DISABLED_CODES: dict[str, dict[str, str]] = {
    "post": {
        "anonymous": "ANONYMOUS_POSTING_DISABLED",
        "user": "USER_POSTING_DISABLED",
    },
    "vote": {
        "anonymous": "ANONYMOUS_VOTING_DISABLED",
        "user": "USER_VOTING_DISABLED",
    },
    "comment": {
        "anonymous": "ANONYMOUS_COMMENTING_DISABLED",
        "user": "USER_COMMENTING_DISABLED",
    },
}

_DISABLED_DETAILS: dict[str, str] = {
    "post": "该看板当前不允许你的身份发布反馈",
    "vote": "该看板当前不允许你的身份投票",
    "comment": "该看板当前不允许你的身份评论",
}


def identity_role(identity: Identity) -> str | None:
    """身份折成角色等级。

    未识别视同 anonymous：写操作会先签发匿名身份，所以「没 cookie」不影响
    能不能发 / 投 / 评，只影响能不能对自己历史数据行使权利。
    """
    if isinstance(identity, AuthenticatedUser):
        return "admin" if identity.is_admin else "user"
    return "anonymous"


def required_role(board: Board, capability: BoardCapability) -> str:
    """该能力要求的角色；缺键按最宽松的 anonymous 处理，避免脏数据把看板锁死。"""
    return (board.permissions or {}).get(capability, "anonymous")


def role_allows(board: Board, capability: BoardCapability, role: str | None) -> bool:
    if role is None:
        return False
    threshold = required_role(board, capability)
    return ROLE_LEVEL.get(role, -1) >= ROLE_LEVEL.get(threshold, 0)


def board_allows(board: Board, capability: BoardCapability, identity: Identity) -> bool:
    return role_allows(board, capability, identity_role(identity))


def board_capabilities(board: Board, role: str | None) -> dict[str, bool]:
    """响应里的能力位，前端只用于入口显隐。"""
    return {
        capability: role_allows(board, capability, role)  # type: ignore[arg-type]
        for capability in BOARD_CAPABILITIES
    }


def ensure_board_allows(
    board: Board, capability: BoardCapability, identity: Identity
) -> None:
    if board_allows(board, capability, identity):
        return
    role = identity_role(identity) or "anonymous"
    raise AppException(
        403,
        code=_DISABLED_CODES[capability][role],
        detail=_DISABLED_DETAILS[capability],
    )
