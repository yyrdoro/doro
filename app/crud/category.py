from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Category


#查询全部分类数据
async def list_categories(db: AsyncSession) -> list[Category]:
    stmt = select(Category).order_by(Category.sort_order.asc(), Category.id.asc())
    #先按 sort_order 排，ort_order 一样的按 id 排
    return list((await db.scalars(stmt)).all()) #.scalars:只取查询里的【ORM 对象】