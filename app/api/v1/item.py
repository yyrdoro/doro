import logging
from decimal import Decimal

from fastapi import APIRouter, Query
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import CurrentUser, DbSession, OptionalUser, Pagination
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.money import money
from app.core.responses import ok
from app.core.time import utcnow
from app.crud import favorite as favorite_crud
from app.crud import item as item_crud
from app.models.enums import ItemStatus
from app.schemas.item import ItemBriefOut, ItemCreateRequest, ItemDetailOut, ItemOut, ItemUpdateRequest

router = APIRouter(prefix="/items", tags=["商品"])

@router.post("", summary="发布商品", status_code=201)
async def create_item(
    payload: ItemCreateRequest,  # 前端传的创建商品参数，Pydantic自动校验
    user: CurrentUser,           # 依赖注入：当前登录用户（已经过access_token校验）
    db: DbSession                # 数据库异步会话依赖
):
    # 校验：传入的分类id是否真实存在
    if await item_crud.get_category(db, payload.category_id) is None:
        raise BadRequestError("分类不存在")

    # 调用crud层创建商品
    item = await item_crud.create(
        db,
        seller_id=user.id,
        title=payload.title,
        description=payload.description,
        price=payload.price,
        original_price=payload.original_price,
        category_id=payload.category_id,
        condition_level=payload.condition_level.value,  # 枚举取 .value，拿到原始字符串
        publish_at=utcnow(),
    )
    # ORM对象转ItemOut输出模型，统一返回
    return ok(ItemOut.model_validate(item), message="发布成功", status_code=201)
    #201 语义：资源创建成功，POST 新增接口标准状态码。




@router.get("", summary="商品列表")
async def list_items(
    db: DbSession,
    page: Pagination,
    category_id: int | None = Query(None, gt=0, description="分类ID"),
    keyword: str | None = Query(None, max_length=50, description="标题关键词"),
    min_price: Decimal | None = Query(None, ge=0, description="最低价"),
    max_price: Decimal | None = Query(None, ge=0, description="最高价"),
    sort: str = Query("latest", description="latest | price_asc | price_desc | popular"),
):
    # 校验：最低价不能大于最高价
    if min_price is not None and max_price is not None and min_price > max_price:
        raise BadRequestError("min_price 不能大于 max_price")

    # 调用crud查询当前页数据，rows = [(item, nickname), (item, nickname)...]
    rows = await item_crud.list_items(    #list_items:这里指item_crud里的函数
        db,
        category_id=category_id,
        keyword=keyword,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        offset=page.offset,
        limit=page.page_size,
    )
    # 查询符合条件的商品总数，用来分页
    total = await item_crud.count_items(
        db,
        category_id=category_id,
        keyword=keyword,
        min_price=min_price,
        max_price=max_price,
    )
    # 循环解析每一行 (ORM商品对象、卖家昵称)，组装成 ItemBriefOut 输出模型
    items = [
        ItemBriefOut.model_validate(  #`model_validate()` 是 Pydantic V2 的方法，作用：把原始数据，转成这个模型的实例对象。
            {
                "id": item.id,
                "title": item.title,
                "price": money(item.price),
                "cover_image": item.cover_image,
                "category_id": item.category_id,
                "view_count": item.view_count,
                "favorite_count": item.favorite_count,
                "publish_at": item.publish_at,
                "seller_id": item.seller_id,
                "seller_nickname": nickname,
            }
        )
        for item, nickname in rows
    ]
    #1. 遍历 rows，每次解包得到 `item`、`nickname`
    #2. 用 item 的各个属性 + nickname，拼成一个字典
    #3. 传给 `ItemBriefOut.model_validate(字典)`，生成 Pydantic 对象
    #4. 外面的 `[]` 把每一个Pydantic对象收集起来，最后得到items列表

    # 返回分页结果
    return ok(
        {
            "items": items,  # 当前页商品列表（简版）
            "total": total,  # 符合筛选条件的总条数
            "page": page.page,  # 当前页码
            "page_size": page.page_size,  # 每页条数
            "has_more": page.offset + len(items) < total,  # 是否还有下一页
        }
    )





logger = logging.getLogger(__name__)
#`logging`：Python 内置日志模块
#`get_logger(__name__)`:获取一个日志实例
#`__name__`：当前这个 py 文件的模块名（比如 `app.api.item`）
#作用：打日志的时候，能一眼看出来这条日志是哪个文件输出的，方便排查问题

#这里单独用这个是为了这个路由有特殊需求：浏览量自增就算失败，也不能不让用户看到商品详情,所以不能直接报错

@router.get("/mine", summary="我发布的商品")
async def list_my_items(
    user: CurrentUser,
    db: DbSession,
    page: Pagination,
    status: ItemStatus | None = Query(None, description="按状态筛选"),
):
    rows = await item_crud.list_by_seller(
        db, user.id, status=status, offset=page.offset, limit=page.page_size
    )
    total = await item_crud.count_by_seller(db, user.id, status=status)
    return ok({
        "items": [ItemOut.model_validate(it) for it in rows],
        "total": total,
        "page": page.page,
        "page_size": page.page_size,
        "has_more": page.offset + len(rows) < total,
    })


@router.get("/{item_id}", summary="商品详情")
async def get_item_detail(item_id: int, db: DbSession, user: OptionalUser):
    row = await item_crud.get_detail(db, item_id)  # 联表查商品+卖家昵称、头像
    if row is None:
        raise NotFoundError("商品不存在")
    item, nickname, avatar = row

    is_favorited = False
    if user is not None:  # 登录用户才去查收藏状态；游客固定 False
        is_favorited = await favorite_crud.exists(db, user.id, item.id)

    data = ItemDetailOut.model_validate({
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "price": money(item.price),
        "original_price": money(item.original_price),
        "condition_level": item.condition_level,
        "status": item.status,
        "stock": item.stock,
        "cover_image": item.cover_image,
        "view_count": item.view_count + 1,   # 给前端返回+1之后的浏览数；数据库自增在下面单独执行
        "favorite_count": item.favorite_count,
        "category_id": item.category_id,
        "seller_id": item.seller_id,
        "publish_at": item.publish_at,
        "created_at": item.created_at,
        "seller_nickname": nickname,
        "seller_avatar": avatar,
        "is_favorited": is_favorited,
    })

    try:
        async with db.begin_nested():   # begin_nested：创建保存点，浏览量自增就算报错，也不会回滚前面查询的结果，详情照样返回给用户
            await item_crud.incr_view_count(db, item.id)
    except SQLAlchemyError:
        logger.warning("view_count 自增失败 item_id=%s", item.id, exc_info=True)

    return ok(data)



@router.put("/{item_id}", summary="修改商品")
async def update_item(
    item_id: int,
    payload: ItemUpdateRequest,
    user: CurrentUser,
    db: DbSession,
):
    # 1. 根据id查商品（用的就是刚才说的轻量 get_by_id，只查本表）
    item = await item_crud.get_by_id(db, item_id)
    if item is None:
        raise NotFoundError("商品不存在")
    # 2. 权限校验：只能改自己发布的商品
    if item.seller_id != user.id:
        raise ForbiddenError("只能修改自己的商品")
    # 3. 业务状态校验：只有在售状态才允许修改
    if item.status != ItemStatus.ON_SALE:
        raise ConflictError("当前状态不允许修改")

    # exclude_unset=True：只拿到前端实际传过来的字段，没传的忽略，适合PATCH式更新
    updates = payload.model_dump(exclude_unset=True) #.model_dump:把 Pydantic 模型实例，转成 Python 字典 dict

    # 循环赋值到ORM对象item上
    for field, value in updates.items(): #`.items()`：同时拿键 + 值一对一对
        setattr(item, field, value) #setattr(对象, 属性名字符串, 值)  作用：给一个对象动态设置属性。
                                    #这里字段经过了`ItemUpdateRequest.model_dump(exclude_unset=True)`提前校验

    await db.flush()          # 刷到数据库，还没commit，拿到数据库自动更新的值（updated_at）
    await db.refresh(item)    # 从数据库重新加载item，同步updated_at这类自动更新字段

    # 判断当前用户是否收藏了这个商品
    #is_favorited = await favorite_crud.exists(db, user.id, item.id)

    # 组装返回给前端的详情结构
    return ok(
        ItemOut.model_validate(item),
        message="修改成功"
    )



@router.post("/{item_id}/off-shelf", summary="下架商品")
async def off_shelf_item(item_id: int, user: CurrentUser, db: DbSession):
    item = await item_crud.get_by_id(db, item_id)
    if item is None:
        raise NotFoundError("商品不存在")
    if item.seller_id != user.id:
        raise ForbiddenError("只能下架自己的商品")
    if item.status == ItemStatus.OFF_SHELF:
        return ok(ItemOut.model_validate(item), message="已下架")
    if item.status != ItemStatus.ON_SALE:
        raise ConflictError("当前状态不允许下架")
    if not await item_crud.off_shelf(db, item.id):
        raise ConflictError("商品状态已变更，请刷新后重试")
    await db.refresh(item)
    return ok(ItemOut.model_validate(item), message="下架成功")


@router.post("/{item_id}/on-shelf", summary="重新上架商品")
async def on_shelf_item(item_id: int, user: CurrentUser, db: DbSession):
    item = await item_crud.get_by_id(db, item_id)
    if item is None:
        raise NotFoundError("商品不存在")
    if item.seller_id != user.id:
        raise ForbiddenError("只能上架自己的商品")
    if item.status == ItemStatus.ON_SALE:
        return ok(ItemOut.model_validate(item), message="已在售")
    if item.status != ItemStatus.OFF_SHELF:
        raise ConflictError("当前状态不允许上架")
    if not await item_crud.back_on_sale(db, item.id):
        raise ConflictError("商品状态已变更，请刷新后重试")
    await db.refresh(item)
    return ok(ItemOut.model_validate(item), message="上架成功")


@router.delete("/{item_id}", summary="删除商品")
async def delete_item(item_id: int, user: CurrentUser, db: DbSession):
    item = await item_crud.get_by_id(db, item_id)
    if item is None:
        raise NotFoundError("商品不存在")
    if item.seller_id != user.id:
        raise ForbiddenError("只能删除自己的商品")
    if item.status not in (ItemStatus.ON_SALE, ItemStatus.OFF_SHELF):
        raise ConflictError("当前状态不允许删除")

    item.deleted_at = utcnow()   # 软删：行还在，只是所有查询都过滤掉
    await db.flush()
    return ok(None, message="删除成功")
