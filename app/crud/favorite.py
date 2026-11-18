from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Favorite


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
