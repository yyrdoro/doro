from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import ConflictError
from app.core.responses import ok
from app.crud import address as address_crud
from app.schemas.address import AddressCreateRequest, AddressOut

router = APIRouter(prefix="/addresses", tags=["收货地址"])

MAX_ADDRESSES = 5


@router.post("", summary="新增收货地址", status_code=201)
async def create_address(payload: AddressCreateRequest, user: CurrentUser, db: DbSession):
    total = await address_crud.count_by_user(db, user.id)
    if total >= MAX_ADDRESSES:
        raise ConflictError(f"最多保存 {MAX_ADDRESSES} 个收货地址")

    data = payload.model_dump()
    is_default = data.pop("is_default")
    # 第一个地址自动设为默认
    if is_default or total == 0:
        await address_crud.clear_default(db, user.id)
        is_default = True

    addr = await address_crud.create(db, user.id, {**data, "is_default": is_default})
    return ok(AddressOut.model_validate(addr), message="添加成功", status_code=201)



@router.get("", summary="我的收货地址")
async def list_addresses(user: CurrentUser, db: DbSession):
    rows = await address_crud.list_by_user(db, user.id)
    return ok([AddressOut.model_validate(a) for a in rows])