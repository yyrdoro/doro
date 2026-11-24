import secrets
from datetime import datetime, timedelta  #`timedelta`：时间加减，这里用来算订单过期时间（30 分钟后过期）

from fastapi import APIRouter, Header

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.money import money
from app.core.responses import ok
from app.crud import item as item_crud
from app.crud import order as order_crud
from app.models.enums import ItemStatus, OrderStatus
from app.schemas.order import OrderCreateOut, OrderCreateRequest

router = APIRouter(prefix="/orders", tags=["订单"])

#生成订单号函数(只是尽量唯一，真正保证不重复，要靠数据库 order_no 的唯一索引约束)
def _new_order_no() -> str:
    # 14 位时间 + 6 位随机；唯一性靠 order_no 的唯一约束兜底
    return f"{datetime.now():%Y%m%d%H%M%S}{secrets.randbelow(10**6):06d}"  #`secrets`：安全随机数模块，用来生成订单号里的随机部分（比 random 安全）
    #格式：`年月日时分秒(14位) + 6位随机数字`
    #`secrets.randbelow(10**6)`：0 ~ 999999 的随机数
    #`:06d`：不足 6 位前面补 0


@router.post("", summary="下单", status_code=201,responses={200: {"description": "重复请求，返回已有订单"}})
async def create_order(
    payload: OrderCreateRequest,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: str = Header(..., alias="Idempotency-Key", description="客户端生成的 UUID"),  #alias="Idempotency-Key":前端的命名,根据这个找key
):
    #幂等：同一个 key 直接返回原订单（必须先查，否则重试会撞"商品已锁定"）
    existing = await order_crud.get_by_idem(db, user.id, idempotency_key)
    if existing is not None:
        return ok(OrderCreateOut(id=existing.id, order_no=existing.order_no,
                                 status=existing.status, amount=money(existing.amount),
                                 expire_at=existing.expire_at), message="订单已存在")

    item = await item_crud.get_by_id(db, payload.item_id)
    if item is None:
        raise NotFoundError("商品不存在")
    if item.seller_id == user.id:
        raise BadRequestError("不能购买自己发布的商品")
    if item.status != ItemStatus.ON_SALE:   # 见下方说明
        raise ConflictError("商品已被锁定或已售出")

    #乐观锁抢商品：version 变了或状态变了都会失败
    if not await item_crud.lock_by_cas(db, item.id, item.version):  #锁定失败
        # 可能是我们自己的并发重试刚刚成功，再查一次幂等
        again = await order_crud.get_by_idem(db, user.id, idempotency_key)
        if again is not None:  #查到订单已存在
            return ok(OrderCreateOut(id=again.id, order_no=again.order_no,
                                     status=again.status, amount=money(again.amount),
                                     expire_at=again.expire_at), message="订单已存在")
        raise ConflictError("商品已被其他人下单")

    # ③ 建订单（商品快照，避免卖家改价影响历史订单）
    order = await order_crud.create(
        db,
        order_no=_new_order_no(),
        buyer_id=user.id,
        seller_id=item.seller_id,
        item_id=item.id,
        item_snapshot={
            "title": item.title,
            "price": money(item.price),
            "cover_image": item.cover_image,
            "category_id": item.category_id,
        },
        amount=item.price,
        idempotency_key=idempotency_key,
        expire_at=datetime.now() + timedelta(minutes=30),
    )
    await order_crud.log_status(
        db, order_id=order.id, from_status=None,
        to_status=OrderStatus.PENDING_PAYMENT, operator_id=user.id, remark="创建订单",
    )

    return ok(OrderCreateOut(id=order.id, order_no=order.order_no,
                             status=OrderStatus.PENDING_PAYMENT,
                             amount=money(order.amount), expire_at=order.expire_at),
              message="下单成功",status_code=201)