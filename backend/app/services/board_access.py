"""看板能力判定：身份 → 角色等级 → 与看板阈值比较。

只有这一个真源：读路径的可见性、写路径的放行、前端能力位都走这里，
避免「接口放开了、按钮没跟上」这类漂移。

两个能力键：
- ``view``：能不能看见这个看板及其反馈；
- ``act``：能不能参与（发布 / 投票 / 评论）。

``view`` 是 ``act`` 的前提，因此「不可查看 ⇒ 不可参与」是判定式的结构性结果，
不依赖库里的数据是否自洽（写入侧另有 ``level(act) ≥ level(view)`` 的校验）。
"""

from __future__ import annotations

from typing import Literal

from app.core.errors import AppException
from app.core.identity import AuthenticatedUser, Identity
from app.models.board import BOARD_CAPABILITIES, ROLE_LEVEL, Board

BoardCapability = Literal["view", "act"]

# 参与被拒时的错误码，按查看者身份区分匿名 / 登录用户。
_DISABLED_CODES: dict[str, str] = {
    "anonymous": "ANONYMOUS_ACTION_DISABLED",
    "user": "USER_ACTION_DISABLED",
}
_ACTION_DISABLED_DETAIL = "该看板当前不允许你的身份参与"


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
    """纯阈值比较，不含 view 前提。业务判断请用 ``board_allows``。"""
    if role is None:
        return False
    threshold = required_role(board, capability)
    return ROLE_LEVEL.get(role, -1) >= ROLE_LEVEL.get(threshold, 0)


def board_allows(board: Board, capability: BoardCapability, identity: Identity) -> bool:
    role = identity_role(identity)
    if not role_allows(board, "view", role):
        return False
    return role_allows(board, capability, role)


def board_capabilities(board: Board, role: str | None) -> dict[str, bool]:
    """响应里的能力位，前端只用于入口显隐。"""
    can_view = role_allows(board, "view", role)
    return {
        "view": can_view,
        "act": can_view and role_allows(board, "act", role),
    }


def ensure_board_allows(
    board: Board, capability: BoardCapability, identity: Identity
) -> None:
    if board_allows(board, capability, identity):
        return
    role = identity_role(identity) or "anonymous"
    raise AppException(
        403,
        code=_DISABLED_CODES.get(role, "USER_ACTION_DISABLED"),
        detail=_ACTION_DISABLED_DETAIL,
    )


def ensure_board_viewable(board: Board, identity: Identity) -> None:
    """看不见就是不存在：一律 404，不返回 403（那会暴露「这里有个看板」）。"""
    if role_allows(board, "view", identity_role(identity)):
        return
    raise AppException(404, code="BOARD_NOT_FOUND", detail="看板不存在")


def ensure_post_viewable(board: Board, identity: Identity) -> None:
    """反馈级别同语义：不可查看的看板下的反馈也当作不存在。"""
    if role_allows(board, "view", identity_role(identity)):
        return
    raise AppException(404, code="POST_NOT_FOUND", detail="反馈不存在")


def validate_permissions(permissions: dict[str, str]) -> None:
    """写入侧校验：参与阈值不能比查看更宽松（看不见却允许参与是无意义组合）。"""
    view = ROLE_LEVEL.get(permissions.get("view", "anonymous"), 0)
    act = ROLE_LEVEL.get(permissions.get("act", "anonymous"), 0)
    if act < view:
        raise AppException(
            422,
            code="BOARD_PERMISSIONS_INVALID",
            detail="「可参与」不能比「可查看」更宽松：能参与的人必须也能看见",
        )


__all__ = [
    "BOARD_CAPABILITIES",
    "BoardCapability",
    "board_allows",
    "board_capabilities",
    "ensure_board_allows",
    "ensure_board_viewable",
    "ensure_post_viewable",
    "identity_role",
    "required_role",
    "role_allows",
    "validate_permissions",
]
