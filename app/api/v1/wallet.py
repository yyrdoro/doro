from fastapi import APIRouter, Header, Query

from app.api.deps import CurrentUser, DbSession, Pagination
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.money import money
from app.core.responses import ok
from app.crud import wallet as wallet_crud
from app.models.enums import WalletTxType
from app.schemas.wallet import RechargeRequest, WalletTransactionOut

router = APIRouter(prefix="/wallet", tags=["钱包"])


@router.get("", summary="我的钱包")
async def get_wallet(user: CurrentUser, db: DbSession):
    wallet = await wallet_crud.get_by_user_id(db, user.id)
    if wallet is None:
        raise NotFoundError("钱包不存在")
    return ok({"balance": money(wallet.balance), "frozen": money(wallet.frozen)})


@router.get("/transactions", summary="我的钱包流水")
async def list_wallet_transactions(
    user: CurrentUser,
    page: Pagination,
    db: DbSession,
    tx_type: WalletTxType | None = Query(None, alias="type", description="按流水类型筛选"),
):
    wallet = await wallet_crud.get_by_user_id(db, user.id)
    if wallet is None:
        raise NotFoundError("钱包不存在")

    rows = await wallet_crud.list_transactions(
        db, wallet.id, tx_type=tx_type, offset=page.offset, limit=page.page_size
    )
    total = await wallet_crud.count_transactions(db, wallet.id, tx_type=tx_type)

    items = [
        WalletTransactionOut.model_validate({
            "id": tx.id,
            "type": tx.type,
            "amount": money(tx.amount),
            "balance_after": money(tx.balance_after),
            "biz_type": tx.biz_type,
            "biz_id": tx.biz_id,
            "remark": tx.remark,
            "created_at": tx.created_at,
        })
        for tx in rows
    ]
    return ok({
        "items": items,
        "total": total,
        "page": page.page,
        "page_size": page.page_size,
        "has_more": page.offset + len(rows) < total,
    })


@router.post("/recharge", summary="充值（模拟支付）")
async def recharge(
    payload: RechargeRequest,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: str = Header(..., alias="Idempotency-Key", description="客户端生成的 UUID"),
        #从请求头 `Idempotency-Key` 读取，客户端生成的 UUID，用来做幂等控制(UUID:客户端生成，用来做幂等key)
):
    #校验幂等 key 长度，防止超长字符串入库。
    if len(idempotency_key) > 64:
        raise BadRequestError("Idempotency-Key 过长")

    wallet = await wallet_crud.get_for_update(db, user.id)  # 调用查询加锁操作（排他行锁）
    if wallet is None:
        raise NotFoundError("钱包不存在")
    #用这个幂等 key 去流水表查询：如果查到记录，代表这个请求已经处理过，不再执行加钱逻辑，直接返回结果。这就是幂等。
    existing = await wallet_crud.get_transaction_by_key(db, wallet.id, idempotency_key)
    if existing is not None:  #幂等：同一个 key 只入账一次
        return ok({"balance": money(wallet.balance), "transaction_id": existing.id}, message="充值成功（重复请求）")
    await wallet_crud.add_balance(db, wallet.id, payload.amount)  # 原子加钱
    await db.refresh(wallet)  # 拿加完后的余额
    tx = await wallet_crud.create_transaction(
        db,
        wallet_id=wallet.id,
        tx_type=WalletTxType.RECHARGE,
        amount=payload.amount,
        balance_after=wallet.balance,
        idempotency_key=idempotency_key,
    )  # 记流水

    return ok({"balance": money(wallet.balance), "transaction_id": tx.id}, message="充值成功")
