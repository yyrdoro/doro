from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import ConflictError, NotFoundError
from app.core.responses import ok
from app.crud import favorite as favorite_crud
from app.crud import item as item_crud
from app.models.enums import ItemStatus

router = APIRouter()


@router.post("/{item_id}/favorite", summary="收藏商品")
async def favorite_item(item_id: int, user: CurrentUser, db: DbSession):
    # 1. 根据商品id查出商品
    item = await item_crud.get_by_id(db, item_id)
    # 判断商品是否存在
    if item is None:
        raise NotFoundError("商品不存在")
    # 判断商品状态：必须是在售才能收藏
    if item.status != ItemStatus.ON_SALE:
        raise ConflictError("商品已下架或已售出")

    # 幂等判断：已经收藏过，直接返回成功，不新增记录、不加收藏数
    if await favorite_crud.exists(db, user.id, item.id):
        return ok({"is_favorited": True, "favorite_count": item.favorite_count}, message="已收藏")

    # 新增一条收藏明细记录（Favorite表插入一行）
    await favorite_crud.create(db, user.id, item.id)
    # 商品收藏数 +1（原子update Item表）
    await favorite_crud.incr_favorite_count(db, item.id)
    # refresh：重新从数据库加载item最新数据，把更新后的favorite_count刷到这个item对象上
    await db.refresh(item)

    # 返回结果
    return ok({"is_favorited": True, "favorite_count": item.favorite_count}, message="收藏成功")
