from typing import cast

from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow

#from app.models.enums import WalletTxType
from app.models.user import Wallet, WalletTransaction


#直接查用户钱包
async def get_by_user_id(db: AsyncSession, user_id: int) -> Wallet | None:
    return await db.scalar(select(Wallet).where(Wallet.user_id == user_id))

#加锁查用户钱包
async def get_for_update(db: AsyncSession, user_id: int) -> Wallet | None:
    # 行锁：同一用户的充值串行执行，并发下不会重复加钱
    return await db.scalar(select(Wallet).where(Wallet.user_id == user_id).with_for_update())
#根据 `user_id` 查询用户钱包记录 `.with_for_update()`行锁。只要这条记录被查到，就会锁住这一行；别的事务如果也要修改这条钱包，会阻塞等待锁释放，避免并发充值重复到账
#排他行锁：其他人能读但不能改


#原子更新钱包余额：`balance = balance + amount`，直接交给数据库计算，不是先读出来再在代码里相加
async def add_balance(db: AsyncSession, wallet_id: int, amount) -> None:
    await db.execute(update(Wallet).where(Wallet.id == wallet_id).values(balance=Wallet.balance + amount))



#根据钱包 ID + 幂等 key 查询流水记录
async def get_transaction_by_key(db: AsyncSession, wallet_id: int, key: str) -> WalletTransaction | None:
    return await db.scalar(
        select(WalletTransaction).where(
            WalletTransaction.wallet_id == wallet_id,
            WalletTransaction.idempotency_key == key,
        )
    )
#`idempotency_key`：幂等号。同一个 key 只能处理一次，用来防止同一个充值请求重复执行
#查到说明这笔充值已经处理过了，直接走幂等返回，不再加钱

#创建一条钱包流水记录
async def create_transaction(
    db: AsyncSession, *, wallet_id: int, tx_type: str, amount, balance_after,
    idempotency_key: str | None = None, biz_type: str | None = None, biz_id: int | None = None,  #biz_type:业务分类,biz_id:关联业务 id，比如订单 id
) -> WalletTransaction:
    tx = WalletTransaction(
        wallet_id=wallet_id, type=tx_type, amount=amount, balance_after=balance_after,
        idempotency_key=idempotency_key, biz_type=biz_type, biz_id=biz_id,
        created_at=utcnow(),
    )
    db.add(tx)
    await db.flush()
    return tx



#原子 SQL 更新扣款
async def deduct_balance(db: AsyncSession, user_id: int, amount) -> bool:
    """扣款：WHERE balance >= amount 保证不会扣成负数，并发下也安全。"""
    stmt = (
        update(Wallet)
        .where(Wallet.user_id == user_id, Wallet.balance >= amount)
        .values(balance=Wallet.balance - amount)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0  # cast：类型强制转换，告诉IDE result是CursorResult，有rowcount属性

# 流水列表：按钱包查，可按类型过滤，按时间倒序（id 倒序）
async def list_transactions(
    db: AsyncSession,
    wallet_id: int,
    *,
    tx_type: str | None = None,
    offset: int = 0,
    limit: int = 10,
) -> list[WalletTransaction]:
    stmt = select(WalletTransaction).where(WalletTransaction.wallet_id == wallet_id)
    if tx_type is not None:
        stmt = stmt.where(WalletTransaction.type == tx_type)
    stmt = stmt.order_by(WalletTransaction.id.desc()).offset(offset).limit(limit)
    return list((await db.scalars(stmt)).all())


async def count_transactions(
    db: AsyncSession, wallet_id: int, *, tx_type: str | None = None
) -> int:
    stmt = select(func.count()).select_from(WalletTransaction).where(
        WalletTransaction.wallet_id == wallet_id
    )
    if tx_type is not None:
        stmt = stmt.where(WalletTransaction.type == tx_type)
    return (await db.execute(stmt)).scalar_one()


#给用户加钱。返回 False 表示没有钱包（调用方负责补建）。
async def credit(db: AsyncSession, user_id: int, amount) -> bool:
    stmt = update(Wallet).where(Wallet.user_id == user_id).values(balance=Wallet.balance + amount)
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0