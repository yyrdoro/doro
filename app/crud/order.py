from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order, OrderStatusLog


#根据幂等 key 查询订单（下单前先校验幂等，同一个买家 + 同一个幂等 key，不会重复创建订单）
async def get_by_idem(db: AsyncSession, buyer_id: int, key: str) -> Order | None:
    return await db.scalar(
        select(Order).where(Order.buyer_id == buyer_id, Order.idempotency_key == key)
    )

#创建订单
async def create(
    db: AsyncSession,
    *,
    order_no: str,
    buyer_id: int,
    seller_id: int,
    item_id: int,
    item_snapshot: dict,
    amount: Decimal,
    idempotency_key: str,
    expire_at: datetime,
) -> Order:
    order = Order(
        order_no=order_no,
        buyer_id=buyer_id,
        seller_id=seller_id,
        item_id=item_id,
        item_snapshot=item_snapshot,
        amount=amount,
        idempotency_key=idempotency_key,
        expire_at=expire_at,
    )
    db.add(order)
    await db.flush()   #不立刻提交，目的是立刻拿到 order 的自增主键 id（status 是 server_default，暂不读）
    return order

#订单状态流水日志函数：记录每一次订单状态流转（待支付→已支付→已关闭等）
async def log_status(
    db: AsyncSession,
    *,
    order_id: int,
    from_status: str | None,
    to_status: str,
    operator_id: int | None,
    remark: str | None = None,
) -> None:
    db.add(
        OrderStatusLog(
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            operator_id=operator_id,
            remark=remark,
            created_at=datetime.now(),
        )
    )
    await db.flush()