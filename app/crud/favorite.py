from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Favorite, Item


#判断某个用户是否收藏了这个商品
async def exists(db: AsyncSession, user_id: int, item_id: int) -> bool:
    """
    :param db: 数据库会话
    :param user_id: 用户id
    :param item_id: 商品id
    :return: True=已收藏，False=未收藏
    """
    # 只查询收藏表的id（不需要查全部字段，性能更好）
    stmt = select(Favorite.id).where(Favorite.user_id == user_id, Favorite.item_id == item_id)
    # scalar：拿到第一条结果；查到id → 不为None，返回True；查不到 → None，返回False
    return (await db.scalar(stmt)) is not None





async def create(db: AsyncSession, user_id: int, item_id: int) -> Favorite:
    # 新建收藏ORM实例：用户id、商品id、当前时间
    fav = Favorite(user_id=user_id, item_id=item_id, created_at=datetime.now())
    # 把对象加到session里，标记待插入
    db.add(fav)
    # flush：立刻把SQL发给数据库执行插入，但不提交事务
    await db.flush()
    # 返回这条收藏记录（此时fav.id已经被数据库回填出来了）
    return fav


async def incr_favorite_count(db: AsyncSession, item_id: int, delta: int = 1) -> None:
    # 原子增减，避免并发下丢计数；delta 可以是 -1（取消收藏时用）
    await db.execute(
        update(Item).where(Item.id == item_id).values(favorite_count=Item.favorite_count + delta)
    )
