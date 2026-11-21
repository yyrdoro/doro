from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Favorite, Item
from app.models.user import User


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




#添加收藏
async def create(db: AsyncSession, user_id: int, item_id: int) -> Favorite:
    # 新建收藏ORM实例：用户id、商品id、当前时间
    fav = Favorite(user_id=user_id, item_id=item_id, created_at=datetime.now())
    # 把对象加到session里，标记待插入
    db.add(fav)
    # flush：立刻把SQL发给数据库执行插入，但不提交事务
    await db.flush()
    # 返回这条收藏记录（此时fav.id已经被数据库回填出来了）
    return fav



#原子更新商品收藏数量
async def incr_favorite_count(db: AsyncSession, item_id: int, delta: int = 1) -> None:
    # 原子增减，避免并发下丢计数；delta 可以是 -1（取消收藏时用）
    await db.execute(
        update(Item)
        .where(Item.id == item_id)
        .values(favorite_count=func.greatest(Item.favorite_count + delta, 0)) #greatest 在后面2个数字中取最大的那个，防止收藏数为负
    )




#删除收藏
async def remove(db: AsyncSession, user_id: int, item_id: int) -> bool:
    # 删除收藏记录：匹配用户+商品
    stmt = delete(Favorite).where(Favorite.user_id == user_id, Favorite.item_id == item_id)
    result = await db.execute(stmt)
    # rowcount：本次SQL实际删掉的行数
    return result.rowcount > 0

#单独查指定商品的 `favorite_count`（收藏数量）
async def get_favorite_count(db: AsyncSession, item_id: int) -> int | None:
    return await db.scalar(select(Item.favorite_count).where(Item.id == item_id))



#查询当前用户的收藏列表
async def list_by_user(
    db: AsyncSession, user_id: int, offset: int, limit: int
) -> list[tuple[Favorite, Item | None, str | None]]: #Favorite对象, Item对象或者None, 卖家昵称字符串或者None
    stmt = (
        select(Favorite, Item, User.nickname)
        # 左外连接：商品不存在/软删，Favorite记录依然保留
        .outerjoin(Item, Item.id == Favorite.item_id)
        .outerjoin(User, User.id == Item.seller_id)
        .where(Favorite.user_id == user_id)
        .order_by(Favorite.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(stmt)
    return list(result.all())


#统计收藏数量
async def count_by_user(db: AsyncSession, user_id: int) -> int:
    # 只统计收藏记录本身，不受商品删除影响
    stmt = select(func.count()).select_from(Favorite).where(Favorite.user_id == user_id)
    return await db.scalar(stmt)
