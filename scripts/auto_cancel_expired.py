"""手动/定时运行一次"超时未支付自动取消"（调试或运维用）。

服务运行时，`app/main.py` 的 lifespan 会自动每 5 分钟执行一次，
通常不需要单独跑这个脚本；保留它用于手动触发或独立部署。
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# 任务计划/服务外运行时的默认工作目录可能不是项目根：
# ① 切到项目根目录，pydantic-settings 才能读到 .env
# ② 把项目根加进 sys.path，才能 import app.*
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.session import engine
from app.services.auto_cancel import run_once

logger = logging.getLogger("auto_cancel")


async def main() -> None:
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / "auto_cancel.log", encoding="utf-8"),
        ],
    )
    cancelled, has_more = await run_once()
    logger.info("本轮取消 %s 单%s", cancelled, "（还有剩余，下一轮继续）" if has_more else "")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
