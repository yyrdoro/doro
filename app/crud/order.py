from datetime import datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.models.enums import OrderStatus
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
    address_snapshot: dict | None = None,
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
        address_snapshot=address_snapshot,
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
            created_at=utcnow(),
        )
    )
    await db.flush()




# 组装查询条件的函数，把不为None的筛选条件放进条件列表
def _filters(
    *, buyer_id: int | None = None, seller_id: int | None = None, status: str | None = None
) -> list:
    conds = []
    if buyer_id is not None:
        conds.append(Order.buyer_id == buyer_id)  # 筛选买家
    if seller_id is not None:
        conds.append(Order.seller_id == seller_id)  # 筛选卖家
    if status is not None:
        conds.append(Order.status == status)  # 筛选订单状态
    return conds

# 分页查询订单列表
async def list_orders(
    db: AsyncSession,
    *,
    buyer_id: int | None = None,
    seller_id: int | None = None,
    status: str | None = None,
    offset: int = 0,  # 跳过多少条
    limit: int = 10,  # 一页拿多少条
) -> list[Order]:
    stmt = (
        select(Order)
        .where(*_filters(buyer_id=buyer_id, seller_id=seller_id, status=status))
        .order_by(Order.id.desc())     # 主键倒序=下单时间倒序，且能走索引 (按id倒序，新订单在最前面；id主键自带索引，查询快)
        .offset(offset)
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())

# 统计符合条件的总条数（分页必须，用来算总页数）
async def count_orders(
    db: AsyncSession,
    *,
    buyer_id: int | None = None,
    seller_id: int | None = None,
    status: str | None = None,
) -> int:
    stmt = (
        select(func.count())
        .select_from(Order)
        .where(*_filters(buyer_id=buyer_id, seller_id=seller_id, status=status))
    )
    return (await db.execute(stmt)).scalar_one()


#状态 CAS 原子更新(更新订单状态到待发货)
async def mark_paid(db: AsyncSession, order_id: int) -> bool:
    """CAS：只有仍处于待支付时才能改成待发货，防并发重复支付。"""
    stmt = (
        update(Order)
        .where(Order.id == order_id, Order.status == OrderStatus.PENDING_PAYMENT)
        .values(status=OrderStatus.PENDING_SHIPMENT, paid_at=utcnow())
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


#CAS原子更新订单为已取消：只有订单当前状态等于 from_status 才更新成功
async def mark_cancelled(db: AsyncSession, order_id: int, from_status: str, reason: str | None) -> bool:
    stmt = (
        update(Order)
        .where(Order.id == order_id, Order.status == from_status)
        .values(status=OrderStatus.CANCELLED, cancelled_at=utcnow(), cancel_reason=reason)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


#CAS原子更新订单为【已发货】
async def mark_shipped(
    db: AsyncSession, order_id: int, from_status: str, tracking_no: str | None = None
) -> bool:
    stmt = (
        update(Order)
        .where(Order.id == order_id, Order.status == from_status)
        .values(status=OrderStatus.SHIPPED, shipped_at=utcnow(), tracking_no=tracking_no)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


#CAS原子更新订单为【已完成】
async def mark_completed(db: AsyncSession, order_id: int, from_status: str) -> bool:
    stmt = (
        update(Order)
        .where(Order.id == order_id, Order.status == from_status)
        .values(status=OrderStatus.COMPLETED, completed_at=utcnow())
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


#ai工具查订单
async def list_orders_for_ai(
    db: AsyncSession,
    *,
    user_id: int,
    role: str,
    status: str | None = None,
    order_no: str | None = None,
    limit: int = 5,
) -> list[Order]:
    conds = []    #查询条件列表
    if role == "bought":
        conds.append(Order.buyer_id == user_id)
    elif role == "sold":
        conds.append(Order.seller_id == user_id)
    else:
        raise ValueError(f"invalid role: {role}")

    if status is not None:
        conds.append(Order.status == status)
    if order_no is not None:
        conds.append(Order.order_no == order_no)

    stmt = (
        select(Order)
        .where(*conds)
        .order_by(Order.id.desc())
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())