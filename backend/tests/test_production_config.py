"""A5：生产配置校验、Secure cookie 与 ADMIN_EMAILS 升降级。"""

from __future__ import annotations

import time

import jwt
import pytest
from fastapi import Response
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import set_session_cookies

SECRET = "production-rehearsal-secret-0123456789abcdef"
SESSION_SECRET = "production-rehearsal-session-0123456789abcdef"


@pytest.fixture
def prod_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "sso_secrets", [SECRET])
    monkeypatch.setattr(settings, "session_jwt_secret", SESSION_SECRET)
    monkeypatch.setattr(settings, "admin_emails", "admin@example.com")
    monkeypatch.setattr(settings, "sso_return_to_default", "/")


def make_settings(**overrides) -> Settings:
    base = {
        "environment": "production",
        "database_url": "postgresql+asyncpg://feedback:pw@postgres:5432/feedback",
        "sso_secrets": ["a" * 64],
        "session_jwt_secret": SESSION_SECRET,
        "s3_endpoint_internal": "http://rustfs:9000",
        "s3_access_key": "access",
        "s3_secret_key": "secret",
        "public_origin": "https://feedback.example.com",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_production_config_accepts_complete_settings() -> None:
    config = make_settings()

    assert config.is_production is True
    assert config.database_url.startswith("postgresql")


def test_base_path_is_normalized_and_validated() -> None:
    assert make_settings().base_prefix == ""
    assert (
        make_settings(
            base_path="/feedback/", public_origin="https://h.example/feedback"
        ).base_path
        == "feedback"
    )
    assert (
        make_settings(
            base_path="a/b", public_origin="https://h.example/a/b"
        ).base_prefix
        == "/a/b"
    )
    with pytest.raises(ValidationError):
        make_settings(base_path="a b")


def test_public_origin_must_match_base_path() -> None:
    config = make_settings(
        base_path="feedback", public_origin="https://feedback.example.com/feedback"
    )
    assert config.base_prefix == "/feedback"

    with pytest.raises(ValidationError):
        make_settings(
            base_path="feedback", public_origin="https://feedback.example.com"
        )


def test_s3_bucket_is_validated_as_url_path() -> None:
    assert make_settings(s3_bucket="media").s3_bucket == "media"
    with pytest.raises(ValidationError):
        make_settings(s3_bucket="media/public")
    with pytest.raises(ValidationError):
        make_settings(s3_bucket="Media")


@pytest.mark.parametrize(
    "overrides",
    [
        {"database_url": "sqlite+aiosqlite:///./feedback.db"},
        {"sso_secrets": []},
        {"session_jwt_secret": ""},
        {"s3_endpoint_internal": ""},
        {"public_origin": ""},
        {"s3_access_key": ""},
    ],
)
def test_production_config_rejects_incomplete_settings(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        make_settings(**overrides)


def test_secure_cookies_in_production(
    monkeypatch: pytest.MonkeyPatch, prod_env
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    response = Response()
    set_session_cookies(response, access_token="access", refresh_token="refresh")

    headers = response.headers.getlist("set-cookie")
    assert len(headers) == 2
    for header in headers:
        lowered = header.lower()
        assert "httponly" in lowered
        assert "secure" in lowered
        assert "samesite=lax" in lowered

    monkeypatch.setattr(settings, "environment", "development")
    dev_response = Response()
    set_session_cookies(dev_response, access_token="access", refresh_token="refresh")
    assert all(
        "secure" not in header.lower()
        for header in dev_response.headers.getlist("set-cookie")
    )


def test_cookie_secure_defaults_to_environment() -> None:
    assert make_settings().secure_cookies is True
    assert make_settings(environment="development").secure_cookies is False
    # .env 里留空 = 按 environment 推断。
    assert make_settings(cookie_secure="").cookie_secure is None


def test_cookie_secure_can_be_disabled_for_plain_http(
    monkeypatch: pytest.MonkeyPatch, prod_env
) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "cookie_secure", False)
    response = Response()
    set_session_cookies(response, access_token="access", refresh_token="refresh")

    assert all(
        "secure" not in header.lower()
        for header in response.headers.getlist("set-cookie")
    )


def token_for(email: str) -> str:
    return jwt.encode(
        {"email": email, "exp": int(time.time()) + 300},
        SECRET,
        algorithm="HS256",
    )


async def test_admin_emails_toggles_system_admin(
    client: AsyncClient, prod_env, sqlite_conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    """env 命中即系统管理员；移出后下一次请求立即降级，都不写数据库角色。"""

    async def login() -> dict:
        await client.get(
            "/api/sso/jwt",
            params={"token": token_for("bob@example.com"), "return_to": "/"},
            follow_redirects=False,
        )
        return (await client.get("/api/v1/auth/me")).json()

    monkeypatch.setattr(settings, "admin_emails", "")
    plain = await login()
    assert plain["user"]["role"] == "user"
    assert plain["is_system_admin"] is False

    monkeypatch.setattr(settings, "admin_emails", "bob@example.com,alice@example.com")
    promoted = await login()
    assert promoted["user"]["role"] == "system_admin"
    assert promoted["is_admin"] is True
    assert promoted["is_system_admin"] is True
    assert (await client.get("/api/v1/admin/users")).status_code == 200, (
        "系统管理员应能访问管理员端点"
    )

    monkeypatch.setattr(settings, "admin_emails", "")
    demoted = await login()
    assert demoted["user"]["role"] == "user"
    assert demoted["is_admin"] is False
    assert (await client.get("/api/v1/admin/users")).status_code == 403, (
        "撤出 env 后应失去管理员能力"
    )

    row = sqlite_conn.execute(
        "SELECT role FROM users WHERE email=?", ("bob@example.com",)
    ).fetchone()
    assert row == ("user",), "登录不得写入 users.role"


async def test_db_admin_keeps_admin_after_env_removal(
    client: AsyncClient, prod_env, sqlite_conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    """界面授予的 admin 不依赖 ADMIN_EMAILS；不在 env 里的 admin 仍是管理员。"""
    from tests.conftest import insert_user

    insert_user(sqlite_conn, email="carol@example.com", role="admin")
    await client.get(
        "/api/sso/jwt",
        params={"token": token_for("carol@example.com"), "return_to": "/"},
        follow_redirects=False,
    )

    me = (await client.get("/api/v1/auth/me")).json()
    assert me["user"]["role"] == "admin"
    assert me["is_admin"] is True
    assert me["is_system_admin"] is False
    assert (await client.get("/api/v1/admin/users")).status_code == 200
