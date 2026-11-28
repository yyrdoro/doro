import os
import sys
from pathlib import Path
from urllib.parse import urlparse

# ⚠️ 必须在 import app.* 之前设置，settings 在 import 时就固定了。
# 测试库连接串优先读环境变量（CI 用 secrets 注入），本地回退到默认值。
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "mysql+aiomysql://root:123456@127.0.0.1:3306/secondhand_test?charset=utf8mb4",
)
os.environ.setdefault("TEST_DATABASE_URL", TEST_DATABASE_URL)   # 给 helpers.py 复用
os.environ["ENV"] = "test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("JWT_SECRET", "test-secret-key-0123456789abcdef0123456789abcdef")

# 让 `from helpers import ...` 可用（tests/ 不是包的根）
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pymysql
import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from alembic import command
from app.db.base import Base
from app.db.session import engine
from app.main import app

_url = urlparse(TEST_DATABASE_URL)
TEST_DB = (_url.path or "/secondhand_test").lstrip("/")

DB_KW = dict(
    host=_url.hostname or "127.0.0.1",
    port=_url.port or 3306,
    user=_url.username or "root",
    password=_url.password or "",
)


def _ensure_database() -> None:
    conn = pymysql.connect(**DB_KW, charset="utf8mb4", autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{TEST_DB}` DEFAULT CHARACTER SET utf8mb4")
    finally:
        conn.close()


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    """同步 fixture：用 alembic 建表，顺带验证迁移文件。"""
    _ensure_database()
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    yield


# 基础分类：测试里默认用 category_id=1
_SEED_CATEGORIES = (
    "INSERT IGNORE INTO category (id, name, sort_order) VALUES "
    "(1, '数码', 1), (2, '图书', 2), (3, '服饰', 3)"
)


async def _seed_categories():
    async with engine.begin() as conn:
        await conn.execute(text(_SEED_CATEGORIES))


@pytest_asyncio.fixture(autouse=True)
async def _clean_tables():
    # 每个用例开始前保证分类存在（TRUNCATE 会把它们清掉）
    await _seed_categories()
    yield
    async with engine.begin() as conn:
        await conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(text(f"TRUNCATE TABLE `{table.name}`"))
        await conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    await _seed_categories()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _dispose_engine():
    yield
    # 会话结束：把连接池里的连接干净地关掉，避免 "Event loop is closed" 噪音
    await engine.dispose()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
