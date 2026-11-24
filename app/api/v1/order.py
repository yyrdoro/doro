import secrets
from datetime import datetime, timedelta  #`timedelta`：时间加减，这里用来算订单过期时间（30 分钟后过期）

from fastapi import APIRouter, Header, Query

from app.api.deps import CurrentUser, DbSession, Pagination
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.money import money
from app.core.responses import ok
from app.crud import item as item_crud
from app.crud import order as order_crud
from app.models.enums import ItemStatus, OrderStatus
from app.models.order import Order
from app.schemas.order import OrderCreateOut, OrderCreateRequest, OrderDetailOut, OrderListItemOut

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




#转换函数，把 ORM 的 Order 对象 → 前端需要的 OrderListItemOut
def _to_list_item(o) -> OrderListItemOut:
    snap = o.item_snapshot or {}
    return OrderListItemOut.model_validate({
        "id": o.id,
        "order_no": o.order_no,
        "status": o.status,
        "amount": money(o.amount),
        "item_title": snap.get("title"),
        "item_image": snap.get("cover_image"),
        "expire_at": o.expire_at,
        "created_at": o.created_at,
    })


@router.get("", summary="我买到的订单")
async def list_my_orders(
    user: CurrentUser,
    page: Pagination,
    db: DbSession,
    status: OrderStatus | None = Query(None, description="按状态筛选"),
):
    rows = await order_crud.list_orders(
        db, buyer_id=user.id, status=status, offset=page.offset, limit=page.page_size
    )
    total = await order_crud.count_orders(db, buyer_id=user.id, status=status)
    return ok({
        "items": [_to_list_item(o) for o in rows],
        "total": total,
        "page": page.page,
        "page_size": page.page_size,
        "has_more": page.offset + len(rows) < total,
    })


@router.get("/sold", summary="我卖出的订单")
async def list_sold_orders(
    user: CurrentUser,
    page: Pagination,
    db: DbSession,
    status: OrderStatus | None = Query(None, description="按状态筛选"),
):
    rows = await order_crud.list_orders(
        db, seller_id=user.id, status=status, offset=page.offset, limit=page.page_size
    )
    total = await order_crud.count_orders(db, seller_id=user.id, status=status)
    return ok({
        "items": [_to_list_item(o) for o in rows],
        "total": total,
        "page": page.page,
        "page_size": page.page_size,
        "has_more": page.offset + len(rows) < total,
    })


#FastAPI 是从上到下匹配路由，先匹配到哪个就走哪个,`/sold` 是固定文本；`/{order_id}` 是变量占位.
#它可以接住任意字符串FastAPI 先看到 `/{order_id}`，认为 `sold` 就是 `order_id` 的值，
# 直接进入订单详情接口，然后尝试把字符串 `sold` 转成 int，直接报错。它不会继续往下找后面的 /sold。

@router.get("/{order_id}", summary="订单详情")
async def get_order_detail(order_id: int, user: CurrentUser, db: DbSession):
    order = await db.get(Order, order_id)          # 按主键查，最省
    if order is None or user.id not in (order.buyer_id, order.seller_id):
        raise NotFoundError("订单不存在")           # 无权也返回 404，不泄露存在性

    return ok(OrderDetailOut.model_validate({
        "id": order.id,
        "order_no": order.order_no,
        "status": order.status,
        "amount": money(order.amount),
        "item_id": order.item_id,
        "item_snapshot": order.item_snapshot or {},
        "buyer_id": order.buyer_id,
        "seller_id": order.seller_id,
        "expire_at": order.expire_at,
        "paid_at": order.paid_at,
        "shipped_at": order.shipped_at,
        "completed_at": order.completed_at,
        "cancelled_at": order.cancelled_at,
        "cancel_reason": order.cancel_reason,
        "created_at": order.created_at,
    }))