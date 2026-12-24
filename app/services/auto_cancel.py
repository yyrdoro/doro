"""超时未支付订单自动取消：业务逻辑 + 后台循环。

被两处复用：
1. `app/main.py` 的 lifespan：服务启动时后台每 5 分钟跑一次，服务关闭时取消
2. `scripts/auto_cancel_expired.py`：手动/定时运行一次（调试或运维）
"""

import asyncio
import logging

from sqlalchemy import select

from app.core.time import utcnow
from app.crud import item as item_crud
from app.crud import order as order_crud
from app.db.session import SessionLocal
from app.models.enums import OrderStatus
from app.models.order import Order

logger = logging.getLogger("auto_cancel")
BATCH = 200  # 每批最多扫 200 条，防止一次性加载太多数据


async def run_once() -> tuple[int, bool]:
    """扫一批过期订单，返回 (取消数, 是否还有剩余)。"""
    cancelled = 0
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Order.id, Order.item_id)
                .where(
                    Order.status == OrderStatus.PENDING_PAYMENT,
                    Order.expire_at.is_not(None),
                    Order.expire_at < utcnow(),
                )
                .order_by(Order.id)
                .limit(BATCH)
            )
        ).all()

        for order_id, item_id in rows:
            try:
                # ① CAS：只有仍是待支付才取消（防止同时被支付/手动取消）
                if not await order_crud.mark_cancelled(
                    db, order_id, OrderStatus.PENDING_PAYMENT, "超时未支付，系统自动取消"
                ):
                    await db.rollback()
                    continue

                # ② 商品回到在售（单件二手）
                await item_crud.unlock(db, item_id)

                # ③ 状态日志，系统操作用 operator_id=None
                await order_crud.log_status(
                    db,
                    order_id=order_id,
                    from_status=OrderStatus.PENDING_PAYMENT,
                    to_status=OrderStatus.CANCELLED,
                    operator_id=None,
                    remark="超时未支付自动取消",
                )
                await db.commit()
                cancelled += 1
            except Exception:
                await db.rollback()
                logger.exception("自动取消失败 order_id=%s", order_id)

        remaining = (
            await db.execute(
                select(Order.id)
                .where(
                    Order.status == OrderStatus.PENDING_PAYMENT,
                    Order.expire_at.is_not(None),
                    Order.expire_at < utcnow(),
                )
                .limit(1)
            )
        ).first()
    return cancelled, remaining is not None


async def run_forever(interval_seconds: float = 300) -> None:
    """无限循环：立即跑一次，然后每隔 interval_seconds 再跑一次。"""
    while True:
        try:
            cancelled, has_more = await run_once()
            logger.info(
                "本轮取消 %s 单%s",
                cancelled,
                "（还有剩余，下一轮继续）" if has_more else "",
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("自动取消任务执行失败")
        await asyncio.sleep(interval_seconds)
