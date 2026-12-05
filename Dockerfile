# 二手交易平台 API 镜像
FROM python:3.12-slim

# - 不写 .pyc、日志不缓冲（容器里能实时看到输出）
# - 镜像内统一 UTC，和应用/数据库保持一致
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=UTC

WORKDIR /app

# curl 用于 compose 的 healthcheck
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# ── 依赖层：只依赖 pyproject.toml ──────────────────────────────
# 这样改 app/ 里的代码不会让这层缓存失效，重建从 ~110s 降到几秒
COPY pyproject.toml README.md ./
RUN python - <<'PY'
import subprocess
import sys
import tomllib

deps = tomllib.load(open("pyproject.toml", "rb"))["project"]["dependencies"]
subprocess.check_call([sys.executable, "-m", "pip", "install", "--no-cache-dir", *deps])
PY

# ── 代码层 ────────────────────────────────────────────────────
COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic
COPY scripts ./scripts

# --no-deps：依赖上面那层已经装好了，这里只装项目本身
RUN pip install --no-cache-dir --no-deps .

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000

# 启动前先跑迁移，再起服务
ENTRYPOINT ["/entrypoint.sh"]
