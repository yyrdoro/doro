from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDeleteMixin, TimestampMixin
from app.models import enums


# 用户表：存储平台用户基础账号信息
class User(Base,TimestampMixin,SoftDeleteMixin):
    __tablename__ = "user"
    id:Mapped[int] =mapped_column(BigInteger,primary_key=True,autoincrement=True,comment='用户ID')
    username:Mapped[str]=mapped_column(String(32),unique=True,nullable=False,comment='登入名')
    email:Mapped[str|None]=mapped_column(String(128),unique=True,comment='邮箱')
    phone:Mapped[str|None]=mapped_column(CHAR(11),unique=True,comment='手机号')
    password_hash:Mapped[str]=mapped_column(String(128),nullable=False,comment='bcrypt哈希')
    nickname:Mapped[str|None]=mapped_column(String(32),comment='昵称')
    avatar:Mapped[str|None]=mapped_column(String(255),comment='头像')
    bio:Mapped[str|None]=mapped_column(String(200),comment='个人简介')
    status:Mapped[str]=mapped_column(String(16),nullable=False,default=enums.UserStatus.ACTIVE,server_default=enums.UserStatus.ACTIVE,comment='账号状态')
    #`default`：**SQLAlchemy 程序层默认**，Python 代码这边没传值，ORM 在发给 MySQL 之前自动填上；数据库本身不知道这个默认
    #`server_default`：**数据库服务端默认**，建表语句会带上 `DEFAULT 'active'`，哪怕你绕过 ORM 直接写 SQL 插入，不填这个字段，数据库也会自动填充
    last_login_at:Mapped[datetime|None]=mapped_column(DateTime,comment='最后登入时间')



# 用户收货地址表：保存用户的收货地址，一个用户可以多个地址
class UserAddress(Base, TimestampMixin):
    __tablename__ = "user_address"
    __table_args__ = (
        Index("ix_user_address_user", "user_id", "is_default"),
        UniqueConstraint("default_owner", name="uq_user_address_default"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    receiver: Mapped[str] = mapped_column(String(32), nullable=False, comment="收货人")
    phone: Mapped[str] = mapped_column(CHAR(11), nullable=False, comment="联系电话")
    province: Mapped[str] = mapped_column(String(32), nullable=False)
    city: Mapped[str] = mapped_column(String(32), nullable=False)
    district: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str] = mapped_column(String(200), nullable=False, comment="详细地址")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, comment="是否默认地址")
    default_owner: Mapped[int | None] = mapped_column(
        BigInteger,
        Computed("IF(is_default, user_id, NULL)", persisted=False),
        nullable=True,
        comment="生成列：仅默认地址有值，配合唯一索引保证每人一个默认",
    )
    
    
# 钱包表：每个用户唯一一条钱包记录，记录余额、冻结资金、乐观锁版本号
class Wallet(Base, TimestampMixin):
    __tablename__ = "wallet"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), server_default="0.00", nullable=False, comment="可用余额"
    )
    frozen: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), server_default="0.00", nullable=False, comment="冻结金额"
    )
    version: Mapped[int] = mapped_column(Integer, default=0,server_default="0", nullable=False, comment="乐观锁版本号")

# 钱包流水表：记录钱包每一笔资金变动明细（充值、支出、退款等）
class WalletTransaction(Base, TimestampMixin):
    __tablename__ = "wallet_transaction"
    __table_args__ = (
        Index("ix_wallet_tx_wallet", "wallet_id", "id"),
        UniqueConstraint("wallet_id", "idempotency_key", name="uq_wallet_tx_idem"),#UniqueConstraint：SQLAlchemy的联合唯一约束
                                                                                            # 同一个钱包，同一个幂等 key，只能出现一条记录
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    wallet_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("wallet.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(16), nullable=False, comment="流水类型")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, comment="变动金额，收入为正")
    balance_after: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, comment="变动后余额")
    biz_type: Mapped[str | None] = mapped_column(String(16), comment="业务类型")
    biz_id: Mapped[int | None] = mapped_column(BigInteger, comment="业务主键")
    remark: Mapped[str | None] = mapped_column(String(200))
    idempotency_key: Mapped[str | None] = mapped_column(
        String(64), comment="幂等键，保证同一个充值请求只入账一次"
    )

# 刷新令牌表：保存用户的refresh_token哈希，用于续期access_token、支持主动登出撤销
class RefreshToken(Base):
    __tablename__ = "refresh_token"
    __table_args__ = (Index("ix_refresh_token_user", "user_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, comment="sha256(令牌)")
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, comment="撤销时间")
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False,server_default=func.now())
    
