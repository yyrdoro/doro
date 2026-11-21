from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.responses import ok
from app.schemas.user import UserOut, UserUpdateRequest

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
