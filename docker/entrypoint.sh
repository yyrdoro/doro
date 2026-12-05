#!/bin/sh
set -e

echo "[entrypoint] 执行数据库迁移..."
alembic upgrade head

echo "[entrypoint] 初始化基础分类（幂等）..."
python -m scripts.seed_categories || echo "[entrypoint] 分类初始化跳过"

echo "[entrypoint] 启动 uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
