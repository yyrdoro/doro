from datetime import datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import ItemStatus
from app.models.item import Category, Item
from app.models.user import User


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



# 排序白名单：前端传入sort字符串，只能映射这里预定义的排序规则
# 防止SQL注入；不在白名单的key默认走 latest（发布时间倒序）
SORT_MAP = {
    "latest": Item.publish_at.desc(),      # 最新发布
    #`.desc()`：descend，倒序（从新到旧）
    "price_asc": Item.price.asc(),         # 价格升序（便宜在前）
    "price_desc": Item.price.desc(),       # 价格降序（贵的在前）
    "popular": Item.view_count.desc(),      # 热度优先，浏览量高在前
    # 前端传这4个字段的其中一个，查询结果按对应的规则排序
}

#统一组装查询的 WHERE 条件列表，给列表查询、总数查询共用一套筛选规则，保证分页 total 和列表条数对得上。
def _filters(
    *,
    category_id: int | None = None,
    keyword: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
) -> list:
    """
    列表查询、总数查询共用的筛选条件
    好处：列表和统计总数的where条件完全一致，不会出现总数和返回条数对不上
    """
    # 基础条件：商品在售、未软删除
    conds = [Item.status == ItemStatus.ON_SALE, Item.deleted_at.is_(None)]
    #conds :查询时的where条件,把他们全部封装带列表中
    #`is_(None)` 等价于 `deleted_at IS NULL`（SQL 语法）
    if category_id is not None:
        conds.append(Item.category_id == category_id)
    if keyword:
        # 标题模糊匹配，注意：%keyword% 左模糊，索引失效
        conds.append(Item.title.like(f"%{keyword}%"))
    if min_price is not None:
        conds.append(Item.price >= min_price)
    if max_price is not None:
        conds.append(Item.price <= max_price)
    return conds

#商品列表查询
async def list_items(
    db: AsyncSession,
    *,
    category_id: int | None = None,      #筛选分类，不传就不按分类过滤
    keyword: str | None = None,          #搜索关键词，用于标题模糊查询
    min_price: Decimal | None = None,    #价格区间筛选
    max_price: Decimal | None = None,    #价格区间筛选
    sort: str = "latest",                #排序 key，默认 latest
    offset: int = 0,                     #分页偏移量，从第几条开始拿
    limit: int = 10,                     #一页最多返回多少条
) -> list[tuple[Item, str | None]]:
    # 查询Item + 卖家nickname
    stmt = (
        select(Item, User.nickname)
        # ⚠️这里是inner join！卖家用户如果被删了，这条商品直接查不出来，应该改成left join
        .join(User, User.id == Item.seller_id)
        .where(*_filters(category_id=category_id, keyword=keyword,
                         min_price=min_price, max_price=max_price))
        #调用_filters，把查询条件封装成列表，*解包给where
        .order_by(SORT_MAP.get(sort, SORT_MAP["latest"]))
        # 取排序规则，非法sort参数兜底latest
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(stmt)
    # 返回每一行是 (Item对象, nickname字符串)，正好适配你ItemBriefOut里的seller_nickname
    return result.all()

#统计满足筛选条件的商品总条数，给分页用
async def count_items(
    db: AsyncSession,
    *,
    category_id: int | None = None,
    keyword: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
) -> int:
    # 统计符合筛选条件的商品总数，和列表共用_filters，保证分页total一致
    stmt = (
        select(func.count()) #SQLAlchemy 函数，对应 `SELECT COUNT(*)`
        .select_from(Item)
        .where(*_filters(category_id=category_id, keyword=keyword,
                         min_price=min_price, max_price=max_price))
    )
    return (await db.execute(stmt)).scalar_one()


#获取商品详情（联表查询卖家昵称、头像）
async def get_detail(db: AsyncSession, item_id: int) -> tuple[Item, str | None, str | None] | None:
    """
    :param db: 数据库会话
    :param item_id: 商品ID
    :return: (Item对象, 卖家昵称, 卖家头像)，找不到返回None
    """
    stmt = (
        select(Item, User.nickname, User.avatar)  # 查询商品、卖家昵称、卖家头像
        .join(User, User.id == Item.seller_id)    # 联表查询,inner join 用户表，关联卖家(两边必须都匹配上才返回这一行)
        .where(Item.id == item_id, Item.deleted_at.is_(None))  # 指定商品id、并且商品未被删除（软删除）
    )
    row = (await db.execute(stmt)).first()  # 拿到一行结果
    return (row[0], row[1], row[2]) if row else None  # 拆分成元组返回；没查到返回None


#商品浏览量 +1（数据库原子自增）
# #优点：直接在SQL里执行 view_count = view_count + 1，不会出现并发读写丢失计数
async def incr_view_count(db: AsyncSession, item_id: int) -> None:
    await db.execute(
        update(Item).where(Item.id == item_id).values(view_count=Item.view_count + 1)
    )


#根据 id 查单个商品，只查没被软删除的
async def get_by_id(db: AsyncSession, item_id: int) -> Item | None:
    stmt = select(Item).where(Item.id == item_id, Item.deleted_at.is_(None))
    return await db.scalar(stmt)




#CAS 乐观锁锁定商品
async def lock_by_cas(db: AsyncSession, item_id: int, expected_version: int) -> bool:
    """乐观锁：只有 status=on_sale 且 version 没变时，才能把商品锁定。"""
    stmt = (
        update(Item)
        .where(
            Item.id == item_id,
            Item.status == ItemStatus.ON_SALE,
            Item.version == expected_version,
        )
        .values(status=ItemStatus.LOCKED, version=Item.version + 1)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0  #返回 `True` = 锁定成功；`False` = 失败
    #`cast`：语法：cast(目标类型, 变量)，类型强转，只是给类型检查器看的，运行时无效果（告诉类型检查器：`result` 就是 `CursorResult` 类型）
    # `CursorResult`：`CursorResult` 是 SQLAlchemy 同步 `execute()` 执行update / delete / insert这类增改删语句返回的结果对象，它包装了底层数据库驱动的 cursor（游标）


#取消订单 / 订单超时后，把锁定的商品恢复为在售
async def unlock(db: AsyncSession, item_id: int) -> bool:
    """取消/超时后把商品放回在售。只有 locked 才需要恢复。"""
    stmt = (
        update(Item)
        .where(Item.id == item_id, Item.status == ItemStatus.LOCKED)
        .values(status=ItemStatus.ON_SALE, version=Item.version + 1)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


# 卖家自己的商品：所有状态都返回（未软删），按最新发布排序
async def list_by_seller(
    db: AsyncSession,
    seller_id: int,
    *,
    status: str | None = None,
    offset: int = 0,
    limit: int = 10,
) -> list[Item]:
    stmt = select(Item).where(Item.seller_id == seller_id, Item.deleted_at.is_(None))
    if status is not None:
        stmt = stmt.where(Item.status == status)
    stmt = stmt.order_by(Item.id.desc()).offset(offset).limit(limit)
    return list((await db.scalars(stmt)).all())


async def count_by_seller(db: AsyncSession, seller_id: int, *, status: str | None = None) -> int:
    stmt = select(func.count()).select_from(Item).where(
        Item.seller_id == seller_id, Item.deleted_at.is_(None)
    )
    if status is not None:
        stmt = stmt.where(Item.status == status)
    return (await db.execute(stmt)).scalar_one()


# 下架：只有 on_sale 能下架
async def off_shelf(db: AsyncSession, item_id: int) -> bool:
    stmt = (
        update(Item)
        .where(Item.id == item_id, Item.status == ItemStatus.ON_SALE)
        .values(status=ItemStatus.OFF_SHELF, version=Item.version + 1)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


# 重新上架：只有 off_shelf 能上架（locked/sold/on_sale 都不行）
async def back_on_sale(db: AsyncSession, item_id: int) -> bool:
    stmt = (
        update(Item)
        .where(Item.id == item_id, Item.status == ItemStatus.OFF_SHELF)
        .values(status=ItemStatus.ON_SALE, version=Item.version + 1)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0


#CAS原子标记商品为【已售出】
async def mark_sold(db: AsyncSession, item_id: int) -> bool:
    stmt = (
        update(Item)
        .where(Item.id == item_id, Item.status == ItemStatus.LOCKED)
        .values(status=ItemStatus.SOLD, version=Item.version + 1)
    )
    result = await db.execute(stmt)
    return (cast(CursorResult, result).rowcount or 0) > 0