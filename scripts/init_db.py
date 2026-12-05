"""创建开发库和测试库（幂等，可重复执行）。

用法：
    python -m scripts.init_db

连接串优先读环境变量 DATABASE_URL / TEST_DATABASE_URL，
本地回退到 root@127.0.0.1。
"""

import os
from urllib.parse import urlparse

import pymysql

from app.core.config import settings

# 连接串来自 .env / 环境变量，代码里不存口令
DEV_URL = settings.DATABASE_URL
TEST_URL = os.environ.get("TEST_DATABASE_URL") or urlparse(DEV_URL)._replace(
    path="/secondhand_test"
).geturl()


def ensure_database(url: str) -> None:
    parsed = urlparse(url)
    name = (parsed.path or "").lstrip("/")
    if not name:
        raise ValueError(f"连接串里没有数据库名: {url}")

    conn = pymysql.connect(
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 3306,
        user=parsed.username or "root",
        password=parsed.password or "",
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{name}` DEFAULT CHARACTER SET utf8mb4")
        print(f"  {name}: ok")
    finally:
        conn.close()


if __name__ == "__main__":
    print("创建数据库：")
    ensure_database(DEV_URL)
    ensure_database(TEST_URL)
