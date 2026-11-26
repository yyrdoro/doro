from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import PaymentStatus
from app.models.order import Payment


#新增一条支付记录
async def create(db: AsyncSession, *, order_id: int, channel: str, amount, trade_no: str) -> Payment:
    payment = Payment(
        order_id=order_id, channel=channel, amount=amount,
        status=PaymentStatus.SUCCESS, trade_no=trade_no,
        paid_at=datetime.now(), raw_response={"mock": True},
    )
    db.add(payment)
    await db.flush()
    return payment


#将订单对应的支付记录更新为已退款
async def mark_refunded(db: AsyncSession, order_id: int) -> None:
    await db.execute(
        update(Payment).where(Payment.order_id == order_id).values(status=PaymentStatus.REFUNDED)
    )