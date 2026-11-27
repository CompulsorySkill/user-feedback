"""看板权限从三个动作阈值收敛为「可查看 / 参与」两个阈值

`boards.permissions` 从 `{"post", "vote", "comment"}` 重写为 `{"view", "act"}`：

- `view`：能不能看见这个看板及其反馈（旧模型没有这个维度，`0014` 已把 `is_public` 删掉，
  哪块看板曾被隐藏已不可知，因此一律回填 `anonymous`，需要隐藏的看板由管理员重设）。
- `act`：发布 / 投票 / 评论合并成一个阈值。旧三键可以各不相同，合并必然丢信息，
  取**最严格**的一个（最大等级）才不会把原本「仅登录可发」的看板悄悄放开给匿名。
  代价：旧配置里比它宽松的能力会被收紧（例如 `post=user, vote=anonymous` → `act=user`），
  上线后需要在管理界面按需放宽。

Revision ID: 0015_board_permissions_two_keys
Revises: 0014_board_permissions
Create Date: 2026-12-02 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_board_permissions_two_keys"
down_revision: str | None = "0014_board_permissions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_DEFAULT = '{"view": "anonymous", "act": "anonymous"}'
LEGACY_CAPABILITIES = ("post", "vote", "comment")


def _json_object(dialect: str, pairs: list[tuple[str, str]]) -> str:
    """拼出 `json_object('k', v, ...)` / `json_build_object('k', v, ...)` 调用。"""
    builder = "json_object" if dialect == "sqlite" else "json_build_object"
    args: list[str] = []
    for key, value in pairs:
        args.extend([f"'{key}'", value])
    return f"{builder}({', '.join(args)})"


def _extract(dialect: str, capability: str) -> str:
    if dialect == "sqlite":
        return f"json_extract(permissions, '$.{capability}')"
    return f"(permissions ->> '{capability}')"


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    # 等级：anonymous=0 < user=1 < admin=2。取三者最大值即「最严格的那个阈值」。
    rank_case = "CASE {column} WHEN 'admin' THEN 2 WHEN 'user' THEN 1 ELSE 0 END"
    ranks = [
        rank_case.format(column=_extract(dialect, cap)) for cap in LEGACY_CAPABILITIES
    ]
    max_rank = "(SELECT MAX(value) FROM ({}))".format(
        " UNION ALL ".join(f"SELECT {rank} AS value" for rank in ranks)
    )
    act = f"CASE {max_rank} WHEN 2 THEN 'admin' WHEN 1 THEN 'user' ELSE 'anonymous' END"
    op.execute(
        sa.text(
            "UPDATE boards SET permissions = "
            + _json_object(dialect, [("view", "'anonymous'"), ("act", act)])
        )
    )
    # 新写入的默认值也要跟着换形状（SQLite 不支持 ALTER COLUMN，走 batch 重建）。
    with op.batch_alter_table("boards") as batch:
        batch.alter_column(
            "permissions",
            server_default=sa.text(f"'{NEW_DEFAULT}'"),
            existing_type=sa.JSON(),
            existing_nullable=False,
        )


def downgrade() -> None:
    """回到三个动作阈值。

    `act` 展开成三个相同的阈值；`view` 没有旧模型里的对应物，直接丢弃
    （旧模型的可见性维度在 `0014` 里就已经不存在）。若 `view` 比 `act` 严格，
    说明这块看板曾被设成「看不见但可以参与」——那种配置在新模型里本就被校验拒绝，
    这里按 `act` 原样回写。
    """
    dialect = op.get_bind().dialect.name
    act = _extract(dialect, "act")
    op.execute(
        sa.text(
            "UPDATE boards SET permissions = "
            + _json_object(dialect, [(cap, act) for cap in LEGACY_CAPABILITIES])
        )
    )
    with op.batch_alter_table("boards") as batch:
        batch.alter_column(
            "permissions",
            server_default=sa.text(
                """'{"post": "anonymous", "vote": "anonymous", "comment": "anonymous"}'"""
            ),
            existing_type=sa.JSON(),
            existing_nullable=False,
        )
