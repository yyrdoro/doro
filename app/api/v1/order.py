import secrets
from datetime import timedelta  #`timedelta`：时间加减，这里用来算订单过期时间（30 分钟后过期）

from fastapi import APIRouter, Header, Query

from app.api.deps import CurrentUser, DbSession, Pagination
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.money import money
from app.core.responses import ok
from app.core.time import utcnow
from app.crud import address as address_crud
from app.crud import item as item_crud
from app.crud import order as order_crud
from app.crud import payment as payment_crud
from app.crud import wallet as wallet_crud
from app.models.enums import ItemStatus, OrderStatus, WalletTxType
from app.models.order import Order
from app.models.user import Wallet
from app.schemas.order import (
    OrderCancelRequest,
    OrderCreateOut,
    OrderCreateRequest,
    OrderDetailOut,
    OrderListItemOut,
    OrderShipRequest,
)

router = APIRouter(prefix="/orders", tags=["订单"])

#生成订单号函数(只是尽量唯一，真正保证不重复，要靠数据库 order_no 的唯一索引约束)
def _new_order_no() -> str:
    # 14 位时间 + 6 位随机；唯一性靠 order_no 的唯一约束兜底
    return f"{utcnow():%Y%m%d%H%M%S}{secrets.randbelow(10**6):06d}"  #`secrets`：安全随机数模块，用来生成订单号里的随机部分（比 random 安全）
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

    address = await address_crud.get_owned(db, payload.address_id, user.id)
    if address is None:
        raise NotFoundError("收货地址不存在")

    item = await item_crud.get_by_id(db, payload.item_id)
    if item is None:
        raise NotFoundError("商品不存在")
    if item.seller_id == user.id:
        raise BadRequestError("不能购买自己发布的商品")
    if item.status != ItemStatus.ON_SALE:   # 见下方说明
        raise ConflictError("商品已被锁定或已售出")
    # 二手单件：库存固定为 1。若数据被手工改成多件，直接拒绝，
    # 否则"卖出一件即 sold"会把剩余库存丢掉
    if item.stock != 1:
        raise ConflictError("多件商品暂不支持下单")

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
        address_snapshot={
            "receiver": address.receiver,
            "phone": address.phone,
            "province": address.province,
            "city": address.city,
            "district": address.district,
            "detail": address.detail,
        },
        amount=item.price,
        idempotency_key=idempotency_key,
        expire_at=utcnow() + timedelta(minutes=30),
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
        "tracking_no": o.tracking_no,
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
        "address_snapshot": order.address_snapshot or {},
        "buyer_id": order.buyer_id,
        "seller_id": order.seller_id,
        "expire_at": order.expire_at,
        "paid_at": order.paid_at,
        "shipped_at": order.shipped_at,
        "completed_at": order.completed_at,
        "cancelled_at": order.cancelled_at,
        "cancel_reason": order.cancel_reason,
        "tracking_no": order.tracking_no,
        "created_at": order.created_at,
    }))



@router.post("/{order_id}/pay", summary="支付订单（模拟支付）")
async def pay_order(order_id: int, user: CurrentUser, db: DbSession):
    # 1. 根据订单id查询订单
    order = await db.get(Order, order_id)
    # 权限+存在性校验：订单不存在 或者 下单人不是当前登录买家
    if order is None or order.buyer_id != user.id:
        raise NotFoundError("订单不存在")
    # 校验订单状态：不是待支付，不能支付
    if order.status != OrderStatus.PENDING_PAYMENT:
        raise ConflictError("订单当前状态不可支付")
    # 校验订单是否过期
    if order.expire_at is not None and order.expire_at < utcnow():
        raise ConflictError("订单已超时，请重新下单")

    # ① 先抢订单状态（CAS），并发下只有一个请求能成功(防止多付款)
    if not await order_crud.mark_paid(db, order.id):
        raise ConflictError("订单状态已变更，请刷新后重试")

    # ② 再扣款：余额不足会更新 0 行 → 抛异常 → 整个事务回滚（连上面的状态变更一起撤销）
    # 整条路由函数共用同一个 `db`（AsyncSession），并且是靠依赖注入的自动事务机制：
    # 同一个请求里的所有 await db.xxx，都属于同一个数据库事务；只要任意地方抛异常，最后自动 rollback。
    if not await wallet_crud.deduct_balance(db, user.id, order.amount):
        raise ConflictError("余额不足，请先充值")

    # 扣款成功后，重新获取钱包最新余额
    wallet = await wallet_crud.get_by_user_id(db, user.id)
    await db.refresh(wallet)

    # 支付记录
    await payment_crud.create(
        db, order_id=order.id, channel="mock", amount=order.amount,
        trade_no=f"MOCK{secrets.randbelow(10**12):012d}",
    )
    # 钱包流水
    await wallet_crud.create_transaction(
        db, wallet_id=wallet.id, tx_type=WalletTxType.PAYMENT,
        amount=-order.amount, balance_after=wallet.balance,
        biz_type="order", biz_id=order.id,
    )
    # 状态变更日志
    await order_crud.log_status(
        db, order_id=order.id, from_status=OrderStatus.PENDING_PAYMENT,
        to_status=OrderStatus.PENDING_SHIPMENT, operator_id=user.id, remark="支付成功",
    )

    return ok({"order_no": order.order_no, "status": OrderStatus.PENDING_SHIPMENT,
               "balance": money(wallet.balance)}, message="支付成功")


@router.post("/{order_id}/cancel", summary="取消订单")
async def cancel_order(
    order_id: int, payload: OrderCancelRequest, user: CurrentUser, db: DbSession
):
    #根据订单主键查订单
    order = await db.get(Order, order_id)
    # 买家、卖家都可以取消，其他人统一返回404（不泄露订单存在性）
    if order is None or user.id not in (order.buyer_id, order.seller_id):
        raise NotFoundError("订单不存在")
    is_seller = order.seller_id == user.id

    #幂等：已经取消，直接返回成功，不继续走退款、解锁流程
    if order.status == OrderStatus.CANCELLED:
        return ok({"status": OrderStatus.CANCELLED, "refunded": False}, message="订单已取消")

    # 白名单：只有待支付、待发货才允许取消
    if order.status not in (OrderStatus.PENDING_PAYMENT, OrderStatus.PENDING_SHIPMENT):
        raise ConflictError("当前状态不允许取消")

    paid = order.status == OrderStatus.PENDING_SHIPMENT
    from_status = order.status

    # CAS 抢状态，和支付互斥,防止并发支付+取消同时成功
    if not await order_crud.mark_cancelled(db, order.id, from_status, payload.reason):
        raise ConflictError("订单状态已变更，请刷新后重试")

    # 已支付的要退款给买家（卖家从没收到过钱，不用动卖家）
    balance = None
    # 如果是已支付订单：执行退款逻辑
    if paid:
        # add_balanceCAS原子累加（退款永远退给买家，不是操作人）
        await wallet_crud.add_balance(db, order.buyer_id, order.amount)
        wallet = await wallet_crud.get_by_user_id(db, order.buyer_id)
        await db.refresh(wallet)      #下一次刷新查询，防止特殊情况读到旧值
        balance = money(wallet.balance) #返回前端
        # 创建退款流水
        await wallet_crud.create_transaction(
            db, wallet_id=wallet.id, tx_type=WalletTxType.REFUND,
            amount=order.amount, balance_after=wallet.balance,
            biz_type="order", biz_id=order.id,
        )
        # 标记支付记录为已退款
        await payment_crud.mark_refunded(db, order.id)

    # 商品放回在售
    await item_crud.unlock(db, order.item_id)
    # 写入订单状态变更日志，便于排查
    await order_crud.log_status(
        db, order_id=order.id, from_status=from_status,
        to_status=OrderStatus.CANCELLED, operator_id=user.id,
        remark=payload.reason or ("卖家取消" if is_seller else "买家取消"),
    )

    return ok({"status": OrderStatus.CANCELLED, "refunded": paid, "balance": balance},
              message="取消成功" + ("，已退款" if paid else ""))



@router.post("/{order_id}/ship", summary="卖家发货")
async def ship_order(
    order_id: int,
    user: CurrentUser,
    db: DbSession,
    payload: OrderShipRequest | None = None,
):
    # 根据主键查询订单
    order = await db.get(Order, order_id)
    # 权限校验：订单不存在 或者 当前登录用户不是卖家，统一返回404，不泄露订单存在性
    if order is None or order.seller_id != user.id:
        raise NotFoundError("订单不存在")
    # 幂等：已经是已发货状态，直接返回成功，不再往下执行
    if order.status == OrderStatus.SHIPPED:
        return ok(
            {"status": OrderStatus.SHIPPED, "tracking_no": order.tracking_no},
            message="已发货",
        )
    # 状态白名单校验：只能【待发货】才可以发货
    if order.status != OrderStatus.PENDING_SHIPMENT:
        raise ConflictError("当前状态不允许发货")
    tracking_no = (payload.tracking_no.strip() or None) if payload and payload.tracking_no else None
    # CAS原子更新，防止并发下状态被别人改动（比如同时取消、同时发货）
    if not await order_crud.mark_shipped(
        db, order.id, OrderStatus.PENDING_SHIPMENT, tracking_no
    ):
        raise ConflictError("订单状态已变更，请刷新后重试")
    # 写入订单状态变更日志，用于追溯
    await order_crud.log_status(
        db,
        order_id=order.id,
        from_status=OrderStatus.PENDING_SHIPMENT,
        to_status=OrderStatus.SHIPPED,
        operator_id=user.id,
        remark="卖家发货",
    )
    return ok(
        {"status": OrderStatus.SHIPPED, "tracking_no": tracking_no},
        message="发货成功",
    )




@router.post("/{order_id}/confirm", summary="确认收货")
async def confirm_order(order_id: int, user: CurrentUser, db: DbSession):
    # 查订单 + 权限校验：只能买家本人确认
    order = await db.get(Order, order_id)
    if order is None or order.buyer_id != user.id:
        raise NotFoundError("订单不存在")

    # 幂等：已经完成直接返回，不执行结算、商品标记等逻辑
    if order.status == OrderStatus.COMPLETED:
        return ok({"status": OrderStatus.COMPLETED}, message="已确认收货")

    # 状态校验：只能【已发货】才能确认收货
    if order.status != OrderStatus.SHIPPED:
        raise ConflictError("当前状态不允许确认收货")

    # ① CAS原子修改订单为已完成，防止并发冲突
    if not await order_crud.mark_completed(db, order.id, OrderStatus.SHIPPED):
        raise ConflictError("订单状态已变更，请刷新后重试")

    # ② 结算资金：给卖家加余额（担保交易，确认收货才打款）
    if not await wallet_crud.credit(db, order.seller_id, order.amount):
        # credit返回False：卖家没有钱包，直接新建钱包，初始余额就是这笔收入
        db.add(Wallet(user_id=order.seller_id, balance=order.amount))
        await db.flush()

    # 查出卖家钱包，刷新拿到最新余额，用来填交易流水balance_after
    seller_wallet = await wallet_crud.get_by_user_id(db, order.seller_id)
    await db.refresh(seller_wallet)

    # 写入收入流水
    await wallet_crud.create_transaction(
        db, wallet_id=seller_wallet.id, tx_type=WalletTxType.INCOME,
        amount=order.amount, balance_after=seller_wallet.balance,
        biz_type="order", biz_id=order.id,
    )

    # ③ 二手单件商品：标记为已售出，不再可交易
    await item_crud.mark_sold(db, order.item_id)

    # 写入订单状态变更日志
    await order_crud.log_status(
        db, order_id=order.id, from_status=OrderStatus.SHIPPED,
        to_status=OrderStatus.COMPLETED, operator_id=user.id, remark="买家确认收货",
    )
    return ok({
        "status": OrderStatus.COMPLETED,
        "seller_income": money(order.amount),
        "seller_balance": money(seller_wallet.balance),
    }, message="交易完成")
