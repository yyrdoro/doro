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


#根据用户 id 查询该用户所有地址，优先把默认地址放最前面，同优先级按 id 新的在前
async def list_by_user(db: AsyncSession, user_id: int) -> list[UserAddress]:
    stmt = (
        select(UserAddress)
        .where(UserAddress.user_id == user_id)
        .order_by(UserAddress.is_default.desc(), UserAddress.id.desc())
    )
    return list((await db.scalars(stmt)).all())


#修改地址
async def update_fields(db: AsyncSession, addr: UserAddress, data: dict) -> UserAddress:
    for key, value in data.items(): #`.items()` 是字典的方法，返回里面每一组「键、值」。
        setattr(addr, key, value)   # 动态给 addr 对象赋值，把字典里的键值对赋值到模型属性
    await db.flush()               # 发送 SQL 到数据库，事务还没提交
    await db.refresh(addr)         # 从数据库重新拉取最新数据回填对象
    return addr

#删除地址
async def delete(db: AsyncSession, addr: UserAddress) -> None:
    await db.delete(addr)



#设置默认
async def set_default(db: AsyncSession, address_id: int, user_id: int) -> None:
    await db.execute(
        update(UserAddress)
        .where(UserAddress.id == address_id, UserAddress.user_id == user_id)
        .values(is_default=True)
    )