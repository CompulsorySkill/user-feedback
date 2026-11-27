"""角色常量：数据库只存 user / admin；system_admin 由 ADMIN_EMAILS 派生，不落库。"""

from __future__ import annotations

from typing import Final, Literal

ROLE_USER: Final = "user"
ROLE_ADMIN: Final = "admin"
ROLE_SYSTEM_ADMIN: Final = "system_admin"

# 登录用户的有效角色（DB 角色 + env 派生），响应与界面都按这个三值判断。
EffectiveRole = Literal["user", "admin", "system_admin"]
# 数据库里允许的值；写角色接口只能在这两个之间切换。
StoredRole = Literal["user", "admin"]
