"""插入基础分类，方便本地联调；可重复执行。

连接串优先读环境变量 DATABASE_URL（与 app/core/config.py 一致），
本地回退到开发库默认值。
"""
import os
from urllib.parse import urlparse

import pymysql

NAMES = ["数码", "图书", "服饰", "运动", "家居", "乐器", "其他"]

_url = urlparse(
    os.environ.get(
        "DATABASE_URL",
        "mysql+aiomysql://root:123456@127.0.0.1:3306/secondhand_dev?charset=utf8mb4",
    )
)

conn = pymysql.connect(
    host=_url.hostname or "127.0.0.1",
    port=_url.port or 3306,
    user=_url.username or "root",
    password=_url.password or "",
    database=(_url.path or "/secondhand_dev").lstrip("/"),
    charset="utf8mb4",
    autocommit=True,
    # autocommit=True：每条 SQL 执行完立刻提交，不用手动 commit
)
with conn.cursor() as cur:
    for i, name in enumerate(NAMES, start=1):
        # enumerate(NAMES, start=1)：给每个分类生成排序号（从 1 开始）
        cur.execute("INSERT IGNORE INTO category (name, sort_order) VALUES (%s, %s)", (name, i))
    cur.execute("SELECT id, name FROM category ORDER BY id")
    print(cur.fetchall())
conn.close()
