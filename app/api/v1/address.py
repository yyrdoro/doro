from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import ConflictError, NotFoundError
from app.core.responses import ok
from app.crud import address as address_crud
from app.schemas.address import AddressCreateRequest, AddressOut, AddressUpdateRequest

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




@router.put("/{address_id}", summary="修改收货地址")
async def update_address(
    address_id: int, payload: AddressUpdateRequest, user: CurrentUser, db: DbSession
):
    addr = await address_crud.get_owned(db, address_id, user.id)
    if addr is None:
        raise NotFoundError("地址不存在")

    data = payload.model_dump(exclude_unset=True)   #model_dump()：把 Pydantic 模型实例转为 Python 字典
                                                    # exclude_unset=True 前端显式传 `null` → 会保留 `key: None`
                                                    #`exclude_none=True`只要值等于 `None`，直接剔除这条键值对，不管前端有没有传。
    is_default = data.pop("is_default", None)
    if is_default is True:
        await address_crud.clear_default(db, user.id)
        data["is_default"] = True
    elif is_default is False:
        data["is_default"] = False

    if not data:
        return ok(AddressOut.model_validate(addr), message="未修改")

    addr = await address_crud.update_fields(db, addr, data)
    return ok(AddressOut.model_validate(addr), message="修改成功")



@router.delete("/{address_id}", summary="删除收货地址")
async def delete_address(address_id: int, user: CurrentUser, db: DbSession):
    addr = await address_crud.get_owned(db, address_id, user.id)
    if addr is None:
        raise NotFoundError("地址不存在")

    was_default = addr.is_default
    await db.delete(addr)
    await db.flush()

    # 删掉的是默认地址 → 把剩下最新的一条提升为默认
    if was_default:
        remaining = await address_crud.list_by_user(db, user.id)
        if remaining:
            await address_crud.clear_default(db, user.id)
            await address_crud.set_default(db, remaining[0].id, user.id)

    return ok({"deleted": address_id}, message="删除成功")



@router.put("/{address_id}/default", summary="设为默认地址")
async def set_default_address(address_id: int, user: CurrentUser, db: DbSession):
    addr = await address_crud.get_owned(db, address_id, user.id)
    if addr is None:
        raise NotFoundError("地址不存在")

    if not addr.is_default:
        await address_crud.clear_default(db, user.id)
        await address_crud.set_default(db, addr.id, user.id)

    return ok({"id": addr.id, "is_default": True}, message="已设为默认")