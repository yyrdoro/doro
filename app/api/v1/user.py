from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import BadRequestError
from app.core.responses import ok
from app.core.security import hash_password, verify_password
from app.crud import user as user_crud
from app.schemas.user import ChangePasswordRequest, UserOut, UserUpdateRequest

router = APIRouter(prefix="/users", tags=["用户"])

@router.put("/me", summary="修改个人资料")
async def update_me(payload: UserUpdateRequest, user: CurrentUser, db: DbSession):
    # exclude_unset=True：只拿到前端实际传过来的字段，没传的字段不参与更新
    for field, value in payload.model_dump(exclude_unset=True).items():  #.model_dump:把Pydantic模型实例转成Python字典
                                                 #.items()是 Python 字典的方法，把字典变成一组一组`(key, value)`的可迭代对象。
        setattr(user, field, value) #`setattr(user, field, value)` 动态给 `user` 这个 ORM 对象赋值内存里 user 对象立刻更新,
                                    # 后续 `flush/commit` 会把这些修改同步到数据库
    await db.flush()
    return ok(UserOut.model_validate(user), message="修改成功")


@router.put("/me/password", summary="修改密码")
async def change_password(payload: ChangePasswordRequest, user: CurrentUser, db: DbSession):
    if not verify_password(payload.old_password, user.password_hash):
        raise BadRequestError("旧密码不正确")
    if payload.old_password == payload.new_password:
        raise BadRequestError("新密码不能与旧密码相同")

    user.password_hash = hash_password(payload.new_password)
    # 改密即踢下线：撤销所有设备上的 refresh token
    revoked = await user_crud.revoke_all_refresh_tokens(db, user.id)
    await db.flush()

    return ok({"revoked_tokens": revoked}, message="密码已修改，请重新登录")
