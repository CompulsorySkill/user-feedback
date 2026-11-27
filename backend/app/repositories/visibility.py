"""看板可见性 → SQL 条件。

读路径的「过滤不可查看看板」只有这一份实现：列表、搜索、作者候选、标签计数、
首页计数都拼同一个条件，避免某条查询漏掉 `view` 阈值。
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, func

from app.models import Board
from app.models.board import ROLE_LEVEL


def visible_roles(role: str | None) -> list[str] | None:
    """该身份能看见的看板阈值集合；``None`` 表示不过滤（管理员看全部）。"""
    level = ROLE_LEVEL.get(role or "anonymous", 0)
    if level >= ROLE_LEVEL["admin"]:
        return None
    return [name for name, value in ROLE_LEVEL.items() if value <= level]


def board_view_condition(role: str | None) -> ColumnElement[bool] | None:
    """`permissions.view` 阈值不高于身份的看板才可见；缺键按 anonymous。"""
    roles = visible_roles(role)
    if roles is None:
        return None
    view = func.coalesce(Board.permissions["view"].as_string(), "anonymous")
    return view.in_(roles)
