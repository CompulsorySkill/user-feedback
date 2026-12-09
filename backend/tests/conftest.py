"""测试夹具：每个用例一份独立 SQLite 库，schema 由 Alembic 迁移构建。"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic import command
from app.api.deps import get_storage_backend
from app.core.config import settings
from app.core.db import get_session
from app.core.storage import PresignedUpload, StorageObject
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]

# CI 中没有 deploy/.env；测试必须自带可用的密钥与默认值，
# 不能依赖开发机的本地配置。
TEST_SSO_SECRET = "test-sso-secret-0123456789abcdef012345"
TEST_SESSION_SECRET = "test-session-secret-0123456789abcdef012345"


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "app_name", "Feedback")
    monkeypatch.setattr(settings, "sso_secrets", [TEST_SSO_SECRET])
    monkeypatch.setattr(settings, "session_jwt_secret", TEST_SESSION_SECRET)
    monkeypatch.setattr(settings, "admin_emails", "")
    monkeypatch.setattr(settings, "admin_password", "")
    monkeypatch.setattr(settings, "sso_return_to_default", "/")
    monkeypatch.setattr(settings, "rate_limit_enabled", True)


def alembic_config(db_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", db_url)
    return config


def sqlite_url(db_path: Path) -> str:
    return f"sqlite+aiosqlite:///{db_path.as_posix()}"


def sqlite_timestamp(value: datetime) -> str:
    """与 SQLite DATETIME 存储格式一致（naive UTC）。"""
    return value.strftime("%Y-%m-%d %H:%M:%S.%f")


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """迁移到 head 的空库（同步执行，便于同步夹具复用）。"""
    path = tmp_path / "test.db"
    command.upgrade(alembic_config(sqlite_url(path)), "head")
    return path


@pytest.fixture
def sqlite_conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
async def session(db_path: Path) -> AsyncIterator[AsyncSession]:
    """绕过 HTTP 直接跑 service 用例（如需要固定时钟）。"""
    engine = create_async_engine(sqlite_url(db_path))
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            yield session
    finally:
        await engine.dispose()


@pytest.fixture
async def client(db_path: Path) -> AsyncIterator[AsyncClient]:
    engine = create_async_engine(sqlite_url(db_path))
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_session():
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_storage_backend] = lambda: FakeStorage()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as http:
            yield http
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


class FakeStorage:
    """测试用存储：不访问 RustFS，只返回可断言的假 URL。"""

    def __init__(self) -> None:
        self.deleted: list[str] = []
        self.objects: dict[str, bytes] = {}

    def presign_put(
        self, *, object_key: str, content_type: str, host: str
    ) -> PresignedUpload:
        return PresignedUpload(
            object_key=object_key,
            upload_url=f"http://storage.test/{object_key}?signature=fake",
            expires_in=600,
            headers={"Content-Type": content_type},
        )

    def delete_object(self, object_key: str) -> None:
        self.deleted.append(object_key)

    def open_object(self, object_key: str) -> StorageObject:
        from io import BytesIO

        if object_key not in self.objects:
            raise FileNotFoundError(object_key)
        data = self.objects[object_key]
        return StorageObject(
            body=BytesIO(data),
            content_type="application/octet-stream",
            content_length=len(data),
        )


# --------------------------------------------------------------------------- #
# 数据构造
# --------------------------------------------------------------------------- #


def insert_board(
    conn: sqlite3.Connection,
    *,
    slug: str = "product",
    name: str = "功能建议",
    permissions: dict[str, str] | None = None,
) -> int:
    """插入一个看板。`permissions` 只传要改的能力，其余默认 anonymous。"""
    values = {"view": "anonymous", "act": "anonymous"}
    values.update(permissions or {})
    cursor = conn.execute(
        "INSERT INTO boards (slug, name, description, permissions) VALUES (?, ?, ?, ?)",
        (slug, name, None, json.dumps(values)),
    )
    conn.commit()
    return int(cursor.lastrowid)


def insert_user(
    conn: sqlite3.Connection,
    *,
    email: str,
    display_name: str | None = None,
    role: str = "user",
) -> int:
    cursor = conn.execute(
        "INSERT INTO users (email, display_name, role) VALUES (?, ?, ?)",
        (email, display_name, role),
    )
    conn.commit()
    return int(cursor.lastrowid)


def insert_post(
    conn: sqlite3.Connection,
    *,
    board_id: int,
    title: str,
    created_at: datetime,
    content: dict | None = None,
    excerpt: str = "",
    category: str | None = None,
    closed_at: datetime | None = None,
    status: str | None = None,
    author_id: int | None = None,
    anonymous_name: str | None = None,
    vote_count: int = 0,
    comment_count: int = 0,
) -> str:
    """插入一条反馈；推荐传 ``category``（``status`` 由它派生）。

    ``status`` 仅为兼容旧五态夹具保留，按迁移表译成 category：
    open -> NULL、planned -> planned、in_progress -> started、
    completed -> completed、closed -> not_planned。
    """
    import json
    import uuid

    from app.models.post import status_for

    if status is not None:  # 旧夹具语法
        category = {
            "open": None,
            "planned": "planned",
            "in_progress": "started",
            "completed": "completed",
            "closed": "not_planned",
        }[status]

    post_id = uuid.uuid4()
    stamp = sqlite_timestamp(created_at)
    conn.execute(
        "INSERT INTO posts (id, board_id, title, content, excerpt, status, category,"
        " closed_at, author_id, anonymous_name, vote_count, comment_count, created_at,"
        " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            post_id.hex,
            board_id,
            title,
            json.dumps(content or {"type": "doc", "content": []}),
            excerpt,
            status_for(category, closed_at),
            category,
            None if closed_at is None else sqlite_timestamp(closed_at),
            author_id,
            anonymous_name,
            vote_count,
            comment_count,
            stamp,
            stamp,
        ),
    )
    conn.commit()
    _project_mentions(conn, post_id.hex, content)
    return post_id.hex


def insert_comment(
    conn: sqlite3.Connection,
    *,
    post_id: str,
    content: dict,
    parent_id: str | None = None,
    author_id: int | None = None,
) -> str:
    import json
    import uuid

    comment_id = uuid.uuid4()
    conn.execute(
        "INSERT INTO comments (id, post_id, parent_id, content, author_id)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            comment_id.hex,
            post_id,
            parent_id,
            json.dumps(content),
            author_id,
        ),
    )
    conn.commit()
    _project_mentions(conn, post_id, content)
    return comment_id.hex


def _project_mentions(
    conn: sqlite3.Connection, post_id: str, content: dict | None
) -> None:
    """夹具直插库时补上 post_mentions，业务代码默认从投影表读权限。"""
    from app.services.rich_text import mentioned_user_ids

    for user_id in mentioned_user_ids(content or {}):
        conn.execute(
            "INSERT OR IGNORE INTO post_mentions (post_id, user_id) VALUES (?, ?)",
            (post_id, user_id),
        )
    conn.commit()


def insert_upload(
    conn: sqlite3.Connection,
    *,
    object_key: str,
    created_at: datetime,
    identity: str = "anon:test",
    purpose: str = "post_image",
    content_type: str = "image/png",
    size: int = 1024,
) -> None:
    conn.execute(
        "INSERT INTO uploads (object_key, identity, purpose, content_type, size,"
        " created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (
            object_key,
            identity,
            purpose,
            content_type,
            size,
            sqlite_timestamp(created_at),
        ),
    )
    conn.commit()


def insert_changelog(
    conn: sqlite3.Connection,
    *,
    title: str,
    created_at: datetime,
    published: bool = True,
    content: dict | None = None,
) -> str:
    import json
    import uuid

    entry_id = uuid.uuid4()
    stamp = sqlite_timestamp(created_at)
    conn.execute(
        "INSERT INTO changelog_entries (id, title, content, excerpt, is_published,"
        " published_at, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            entry_id.hex,
            title,
            json.dumps(content or {"type": "doc", "content": []}),
            "",
            1 if published else 0,
            stamp if published else None,
            stamp,
            stamp,
        ),
    )
    conn.commit()
    return entry_id.hex


def insert_announcement(
    conn: sqlite3.Connection,
    *,
    title: str,
    created_at: datetime,
    published: bool = True,
    pinned: bool = False,
    content: dict | None = None,
) -> str:
    import json
    import uuid

    entry_id = uuid.uuid4()
    stamp = sqlite_timestamp(created_at)
    conn.execute(
        "INSERT INTO announcements (id, title, content, excerpt, is_published,"
        " is_pinned, published_at, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            entry_id.hex,
            title,
            json.dumps(content or {"type": "doc", "content": []}),
            "",
            1 if published else 0,
            1 if pinned else 0,
            stamp if published else None,
            stamp,
            stamp,
        ),
    )
    conn.commit()
    return entry_id.hex


def insert_vote(
    conn: sqlite3.Connection,
    *,
    post_id: str,
    user_id: int | None = None,
    anonymous_token: str | None = None,
    created_at: datetime | None = None,
) -> None:
    """投票：登录与匿名各一条路径，活跃用户统计只认 `user_id`。"""
    stamp = (
        sqlite_timestamp(created_at)
        if created_at is not None
        else datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")
    )
    values = (post_id, user_id, anonymous_token, stamp)
    conn.execute(
        "INSERT INTO votes (post_id, user_id, anonymous_token, created_at)"
        " VALUES (?, ?, ?, ?)",
        values,
    )
    conn.commit()


def insert_requirement(
    conn: sqlite3.Connection,
    *,
    title: str,
    status: str = "planned",
    priority: str = "medium",
    is_public: bool = False,
    created_at: datetime | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    completed_by_id: int | None = None,
    completed_by_name: str | None = None,
) -> str:
    requirement_id = uuid.uuid4().hex
    now = sqlite_timestamp(created_at or datetime.now(UTC))
    conn.execute(
        "INSERT INTO requirements (id, title, status, priority, is_public,"
        " created_at, updated_at, started_at, completed_at, completed_by_id,"
        " completed_by_name)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            requirement_id,
            title,
            status,
            priority,
            1 if is_public else 0,
            now,
            now,
            None if started_at is None else sqlite_timestamp(started_at),
            None if completed_at is None else sqlite_timestamp(completed_at),
            completed_by_id,
            completed_by_name,
        ),
    )
    conn.commit()
    return requirement_id


def link_requirement(
    conn: sqlite3.Connection, *, post_id: str, requirement_id: str
) -> None:
    conn.execute(
        "INSERT INTO post_requirements (post_id, requirement_id) VALUES (?, ?)",
        (post_id, requirement_id),
    )
    conn.commit()


def insert_requirement_assignee(
    conn: sqlite3.Connection, *, requirement_id: str, user_id: int, name: str
) -> None:
    conn.execute(
        "INSERT INTO requirement_assignees (requirement_id, user_id, name)"
        " VALUES (?, ?, ?)",
        (requirement_id, user_id, name),
    )
    conn.commit()


def insert_mention(conn: sqlite3.Connection, *, post_id: str, user_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO post_mentions (post_id, user_id) VALUES (?, ?)",
        (post_id, user_id),
    )
    conn.commit()
