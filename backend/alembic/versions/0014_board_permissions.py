"""看板权限改为「每能力一个最低角色阈值」，并移除「非公开看板」语义

旧模型是一组「角色 × 能力」布尔开关（`allow_guest_posting` 等），它把单调的角色阶梯
重复编码了两遍，因此允许出现「匿名能发、登录用户不能发」这种非法组合，还额外带来一个
`is_public` 维度（看板能不能被看见）。新模型：

- 每个能力只存「最低角色」：`anonymous < user < admin`（`boards.permissions` 单列 JSON）；
- 管理员恒可，是这条序的顶部，不需要也无法配置；
- 「非公开看板」语义删除——所有看板一律可见，因此 `is_public` 列直接 drop。

回填映射（保持现网行为不变）：`allow_guest_x = true → anonymous`；`false → user`
（旧逻辑下登录用户总能发 / 投 / 评，所以最保守的等价阈值就是 user）。

Revision ID: 0014_board_permissions
Revises: 0013_post_contact
Create Date: 2026-11-28 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_board_permissions"
down_revision: str | None = "0013_post_contact"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_PERMISSIONS = (
    '{"post": "anonymous", "vote": "anonymous", "comment": "anonymous"}'
)

LEGACY_FLAGS = (
    ("allow_guest_posting", "post"),
    ("allow_guest_voting", "vote"),
    ("allow_guest_commenting", "comment"),
)


def _json_object(dialect: str, pairs: list[tuple[str, str]]) -> str:
    """拼出 `json_object('k', v, ...)` / `json_build_object('k', v, ...)` 调用。"""
    builder = "json_object" if dialect == "sqlite" else "json_build_object"
    args: list[str] = []
    for key, value in pairs:
        args.extend([f"'{key}'", value])
    return f"{builder}({', '.join(args)})"


def upgrade() -> None:
    op.add_column(
        "boards",
        sa.Column(
            "permissions",
            sa.JSON(),
            nullable=False,
            server_default=sa.text(f"'{DEFAULT_PERMISSIONS}'"),
        ),
    )

    dialect = op.get_bind().dialect.name
    pairs = [
        (
            capability,
            f"CASE WHEN {flag} THEN 'anonymous' ELSE 'user' END",
        )
        for flag, capability in LEGACY_FLAGS
    ]
    # 注意：非公开看板在这里被当作普通看板处理——移除语义后它们没有别的状态可去。
    op.execute(
        sa.text(f"UPDATE boards SET permissions = {_json_object(dialect, pairs)}")
    )

    for flag, _capability in LEGACY_FLAGS:
        op.drop_column("boards", flag)
    op.drop_column("boards", "is_public")


def downgrade() -> None:
    """回到布尔开关。

    `permissions` 里高于 user 的阈值（admin）在旧模型里的等价物是「匿名与登录用户都不行」，
    也就是两个布尔都为 false，因此 `= 'anonymous'` 反推是精确的。
    `is_public` 一律回填 true：旧信息（哪些看板曾被隐藏）已不可知。
    """
    op.add_column(
        "boards",
        sa.Column(
            "is_public", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
    )
    for flag, capability in LEGACY_FLAGS:
        op.add_column(
            "boards",
            sa.Column(
                flag, sa.Boolean(), nullable=False, server_default=sa.text("true")
            ),
        )
        dialect = op.get_bind().dialect.name
        if dialect == "sqlite":
            expression = f"json_extract(permissions, '$.{capability}') = 'anonymous'"
        else:
            expression = f"(permissions ->> '{capability}') = 'anonymous'"
        op.execute(sa.text(f"UPDATE boards SET {flag} = {expression}"))

    op.drop_column("boards", "permissions")
