from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Category, Item


# 根据分类id查询单个分类
async def get_category(db: AsyncSession, category_id: int) -> Category | None:
    return await db.scalar(select(Category).where(Category.id == category_id))

# 创建商品
async def create(
    db: AsyncSession,
    *,  # 后面全部必须使用关键字传参，不能位置传参
    seller_id: int,
    title: str,
    description: str | None,
    price: Decimal,
    original_price: Decimal | None,
    category_id: int,
    condition_level: str,
    publish_at: datetime,
) -> Item:
    # 组装ORM商品对象
    item = Item(
        seller_id=seller_id,
        title=title,
        description=description,
        price=price,
        original_price=original_price,
        category_id=category_id,
        condition_level=condition_level,
        publish_at=publish_at,
    )
    db.add(item)          # 加入会话，放到内存
    await db.flush()      # 推SQL到数据库，拿到自增id
    await db.refresh(item)# 从数据库刷新回对象，拿到数据库默认生成的 created_at
    return item
