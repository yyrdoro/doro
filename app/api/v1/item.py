from datetime import datetime

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import BadRequestError
from app.core.responses import ok
from app.crud import item as item_crud
from app.schemas.item import ItemCreateRequest, ItemOut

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
        publish_at=datetime.now(),
    )
    # ORM对象转ItemOut输出模型，统一返回
    return ok(ItemOut.model_validate(item), message="发布成功", status_code=201)
    #201 语义：资源创建成功，POST 新增接口标准状态码。
