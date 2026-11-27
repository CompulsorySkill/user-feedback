"""看板权限：只有「可查看」与「参与」两个阈值，管理员恒可，不可查看即不可参与。"""

from __future__ import annotations

import itertools
import time
from datetime import datetime

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.models.board import BOARD_CAPABILITIES, BOARD_ROLES, Board
from app.services.board_access import (
    board_allows,
    board_capabilities,
    identity_role,
    role_allows,
)
from tests.conftest import TEST_SSO_SECRET, insert_board, insert_post

ADMIN_EMAIL = "admin@example.com"
BASE = datetime(2026, 3, 1, 12, 0, 0)


def doc(text: str = "正文") -> dict:
    return {
        "type": "doc",
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


@pytest.fixture(autouse=True)
def dev_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "admin_emails", ADMIN_EMAIL)
    monkeypatch.setattr(settings, "sso_return_to_default", "/")
    monkeypatch.setattr(settings, "rate_limit_enabled", False)


def sso_token(email: str, *, name: str | None = None) -> str:
    payload = {"email": email, "exp": int(time.time()) + 300}
    if name:
        payload["name"] = name
    return jwt.encode(payload, TEST_SSO_SECRET, algorithm="HS256")


async def login(client: AsyncClient, email: str, *, name: str | None = None) -> None:
    response = await client.get(
        "/api/sso/jwt",
        params={"token": sso_token(email, name=name), "return_to": "/"},
        follow_redirects=False,
    )
    assert response.status_code == 302, response.text


def board_with(permissions: dict[str, str]) -> Board:
    board = Board(slug="product", name="功能建议")
    board.permissions = {"view": "anonymous", "act": "anonymous", **permissions}
    return board


def test_only_two_capabilities_exist() -> None:
    assert BOARD_CAPABILITIES == ("view", "act")


# --------------------------------------------------------------------------- #
# 阈值阶梯是结构性的：匿名能做 ⇒ 登录用户能做 ⇒ 管理员能做
# --------------------------------------------------------------------------- #


def test_role_ladder_is_monotone_for_every_combination() -> None:
    for values in itertools.product(BOARD_ROLES, repeat=len(BOARD_CAPABILITIES)):
        board = board_with(dict(zip(BOARD_CAPABILITIES, values, strict=True)))
        for capability in BOARD_CAPABILITIES:
            anonymous = role_allows(board, capability, "anonymous")
            user = role_allows(board, capability, "user")
            admin = role_allows(board, capability, "admin")
            assert user or not anonymous, values
            assert admin or not user, values
            # 管理员恒可：没有任何阈值能把管理员挡在外面。
            assert admin, values


def test_unrecognized_visitor_counts_as_anonymous() -> None:
    """没 cookie 的访客写操作会先拿到匿名身份，所以先按 anonymous 计。"""
    board = board_with({})
    assert identity_role(None) == "anonymous"
    for capability in BOARD_CAPABILITIES:
        assert board_allows(board, capability, None) is True


def test_missing_keys_fall_back_to_anonymous() -> None:
    board = Board(slug="product", name="功能建议")
    board.permissions = {}
    assert role_allows(board, "view", "anonymous") is True
    assert role_allows(board, "act", "anonymous") is True


def test_act_never_outruns_view_even_with_inconsistent_data() -> None:
    """库里写了「看不见却允许参与」时，判定仍然先卡查看。"""
    board = board_with({"view": "admin", "act": "anonymous"})

    for role in ("anonymous", "user"):
        assert board_allows(board, "act", _fake_identity(role)) is False
        assert board_capabilities(board, role) == {"view": False, "act": False}

    assert board_capabilities(board, "admin") == {"view": True, "act": True}


# --------------------------------------------------------------------------- #
# 接口行为
# --------------------------------------------------------------------------- #


async def test_board_response_exposes_two_capability_bits(
    client: AsyncClient, sqlite_conn
) -> None:
    insert_board(sqlite_conn, permissions={"view": "anonymous", "act": "user"})

    body = (await client.get("/api/v1/boards/product")).json()

    assert body["permissions"] == {"view": "anonymous", "act": "user"}
    assert body["can_view"] is True
    assert body["can_act"] is False
    # 三个旧能力位已合并，不再单独返回
    assert "can_post" not in body
    assert "can_vote" not in body
    assert "can_comment" not in body

    await login(client, "alice@example.com", name="Alice")
    as_user = (await client.get("/api/v1/boards/product")).json()
    assert as_user["can_view"] is True
    assert as_user["can_act"] is True

    await login(client, ADMIN_EMAIL, name="管理员")
    as_admin = (await client.get("/api/v1/boards/product")).json()
    assert as_admin["can_view"] is True
    assert as_admin["can_act"] is True


async def test_user_threshold_blocks_anonymous_on_all_actions(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn, permissions={"act": "user"})
    post_id = insert_post(
        sqlite_conn, board_id=board_id, title="仅登录", created_at=BASE
    )

    posting = await client.post(
        "/api/v1/boards/product/posts", json={"title": "匿名", "content": doc()}
    )
    assert posting.status_code == 403
    assert posting.json()["code"] == "ANONYMOUS_ACTION_DISABLED"

    voting = await client.post(f"/api/v1/posts/{post_id}/vote")
    assert voting.status_code == 403
    assert voting.json()["code"] == "ANONYMOUS_ACTION_DISABLED"

    commenting = await client.post(
        f"/api/v1/posts/{post_id}/comments", json={"content": doc("评论")}
    )
    assert commenting.status_code == 403
    assert commenting.json()["code"] == "ANONYMOUS_ACTION_DISABLED"

    detail = (await client.get(f"/api/v1/posts/{post_id}")).json()
    assert detail["can_act"] is False

    await login(client, "alice@example.com", name="Alice")
    assert (
        await client.post(
            "/api/v1/boards/product/posts", json={"title": "登录", "content": doc()}
        )
    ).status_code == 201
    assert (await client.post(f"/api/v1/posts/{post_id}/vote")).status_code == 200
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments", json={"content": doc("评论")}
        )
    ).status_code == 201
    assert (await client.get(f"/api/v1/posts/{post_id}")).json()["can_act"] is True


async def test_admin_threshold_blocks_logged_in_user(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn, permissions={"act": "admin"})
    post_id = insert_post(
        sqlite_conn, board_id=board_id, title="仅管理员", created_at=BASE
    )

    await login(client, "alice@example.com", name="Alice")
    blocked = await client.post(f"/api/v1/posts/{post_id}/vote")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "USER_ACTION_DISABLED"

    await login(client, ADMIN_EMAIL, name="管理员")
    assert (await client.post(f"/api/v1/posts/{post_id}/vote")).status_code == 200


async def test_admin_board_update_merges_permissions(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn, permissions={"act": "anonymous"})
    await login(client, ADMIN_EMAIL, name="管理员")

    response = await client.patch(
        f"/api/v1/admin/boards/{board_id}", json={"permissions": {"act": "user"}}
    )

    assert response.status_code == 200, response.text
    assert response.json()["permissions"] == {"view": "anonymous", "act": "user"}


async def test_admin_board_update_rejects_unknown_role(
    client: AsyncClient, sqlite_conn
) -> None:
    board_id = insert_board(sqlite_conn)
    await login(client, ADMIN_EMAIL, name="管理员")

    response = await client.patch(
        f"/api/v1/admin/boards/{board_id}", json={"permissions": {"act": "guest"}}
    )

    assert response.status_code == 422, response.text


async def test_create_board_rejects_act_looser_than_view(
    client: AsyncClient,
) -> None:
    await login(client, ADMIN_EMAIL, name="管理员")

    response = await client.post(
        "/api/v1/admin/boards",
        json={
            "slug": "secret",
            "name": "秘密看板",
            "permissions": {"view": "user", "act": "anonymous"},
        },
    )

    assert response.status_code == 422, response.text


async def test_patch_rejects_merged_combination_looser_than_view(
    client: AsyncClient, sqlite_conn
) -> None:
    """单键 PATCH 合并后非法也要挡住，且不能改动看板。"""
    board_id = insert_board(sqlite_conn, permissions={"view": "anonymous"})
    await login(client, ADMIN_EMAIL, name="管理员")

    response = await client.patch(
        f"/api/v1/admin/boards/{board_id}",
        json={"permissions": {"view": "admin"}},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "BOARD_PERMISSIONS_INVALID"
    assert (await client.get("/api/v1/boards/product")).json()["permissions"] == {
        "view": "anonymous",
        "act": "anonymous",
    }


def _fake_identity(role: str):
    """构造一个只用于判定函数的身份替身。"""
    from app.core.identity import AuthenticatedUser
    from app.models import User

    if role == "anonymous":
        return None
    user = User(
        email=f"{role}@example.com", role="admin" if role == "admin" else "user"
    )
    user.id = 1
    return AuthenticatedUser(user=user)
