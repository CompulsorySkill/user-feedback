"""领域枚举的单一真源。

放在独立模块是为了打断 ``schemas.post`` 与 ``schemas.requirement`` 的循环导入：
反馈详情要返回「关联需求项」的摘要，需求项详情又要返回「关联反馈」的引用。
"""

from __future__ import annotations

from typing import Literal

# 活跃度：只表示「还要不要管」。
PostStatus = Literal["open", "closed"]
# 处置分类；None 表示还没人看过这条反馈。`status` 是它的派生值。
PostCategory = Literal[
    "backlog", "planned", "started", "completed", "not_planned", "duplicate"
]
PostTimelineEventType = Literal[
    "created", "category_changed", "closed_by_author", "reopened", "edited"
]

RequirementStatus = Literal["planned", "started", "completed"]
RequirementPriority = Literal["high", "medium", "low"]
