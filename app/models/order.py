from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import OrderStatus, PaymentStatus


#订单表：记录二手商品交易订单核心信息，包含幂等键用于防重复下单、商品快照留存下单时刻商品信息，记录订单各关键时间与流转状态
class Order(Base, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("buyer_id", "idempotency_key", name="uq_order_idem"),
        #同一个买家 + 同一个幂等键，只能生成一条订单。
        #前端下单前生成一个唯一 idempotency_key`（UUID），用户疯狂点提交、网络重试，数据库直接拦截重复插入，不会创建多笔订单。
        Index("ix_order_buyer", "buyer_id", "status"),
        Index("ix_order_seller", "seller_id", "status"),
        Index("ix_order_expire", "status", "expire_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, comment="订单号")
    buyer_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="RESTRICT"), nullable=False
    )
    seller_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="RESTRICT"), nullable=False
    )
    item_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("item.id", ondelete="RESTRICT"), nullable=False
    )
    item_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, comment="下单时的商品快照")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, comment="订单金额")
    status: Mapped[str] = mapped_column(
        String(20), default=OrderStatus.PENDING_PAYMENT,
        server_default=OrderStatus.PENDING_PAYMENT, nullable=False, comment="订单状态",
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), comment="幂等键")
    expire_at: Mapped[datetime | None] = mapped_column(DateTime, comment="支付截止时间")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    address_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="下单时的收货地址快照")
    tracking_no: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="物流单号")


#订单状态日志表：流水记录订单每一次状态变更，保存状态前后值、操作人和备注，用于订单轨迹追溯、问题排查与审计
class OrderStatusLog(Base):
    __tablename__ = "order_status_log"
    __table_args__ = (Index("ix_order_log_order", "order_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    operator_id: Mapped[int | None] = mapped_column(BigInteger, comment="操作人，系统操作为空")
    remark: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


#支付记录表：绑定订单，保存支付渠道、支付金额、第三方流水号以及回调原始报文，用于支付处理和对账
class Payment(Base, TimestampMixin):
    __tablename__ = "payment"
    __table_args__ = (UniqueConstraint("order_id", name="uq_payment_order"),)
    #**它不是联合唯一！只是单字段唯一约束，等价于给 `order_id` 加唯一索引：一个订单（order_id）在 payment 表里最多只能有一条支付记录。
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False, comment="支付渠道")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=PaymentStatus.PENDING,
        server_default=PaymentStatus.PENDING, nullable=False,
    )
    trade_no: Mapped[str | None] = mapped_column(String(64), unique=True, comment="渠道流水号")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    raw_response: Mapped[dict | None] = mapped_column(JSON, comment="渠道原始回调，便于对账")