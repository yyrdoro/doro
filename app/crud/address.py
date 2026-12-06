from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserAddress


#统计该用户一共有多少条收货地址。
async def count_by_user(db: AsyncSession, user_id: int) -> int:
    stmt = select(func.count()).select_from(UserAddress).where(UserAddress.user_id == user_id)
    return (await db.execute(stmt)).scalar_one()


#查询一条地址，同时校验归属
async def get_owned(db: AsyncSession, address_id: int, user_id: int) -> UserAddress | None:
    return await db.scalar(
        select(UserAddress).where(UserAddress.id == address_id, UserAddress.user_id == user_id)
    )


#把该用户所有地址的 `is_default` 全部改成 false。
#业务场景：用户要设置新默认地址时，先清除旧的默认。
async def clear_default(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        update(UserAddress).where(UserAddress.user_id == user_id).values(is_default=False)
    )


#新增一条收货地址。
async def create(db: AsyncSession, user_id: int, data: dict) -> UserAddress:
    addr = UserAddress(user_id=user_id, **data)
    db.add(addr)
    await db.flush()
    await db.refresh(addr)   # created_at 是 server_default，必须刷新
    return addr