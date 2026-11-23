from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import NotFoundError
from app.core.money import money
from app.core.responses import ok
from app.crud import wallet as wallet_crud

router = APIRouter(prefix="/wallet", tags=["钱包"])


@router.get("", summary="我的钱包")
async def get_wallet(user: CurrentUser, db: DbSession):
    wallet = await wallet_crud.get_by_user_id(db, user.id)
    if wallet is None:
        raise NotFoundError("钱包不存在")
    return ok({"balance": money(wallet.balance), "frozen": money(wallet.frozen)})