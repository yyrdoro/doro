from typing import Annotated

import jwt  # 导入jwt库，用于捕获jwt相关异常
from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # FastAPI的Bearer鉴权工具
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError  # 自定义未授权异常
from app.core.schemas import PageParams
from app.core.security import decode_token  # 自己封装的JWT解码函数
from app.crud import user as user_crud  # 用户crud模块，用来查用户
from app.db.session import get_db
from app.models.enums import UserStatus  # 用户状态枚举
from app.models.user import User  # 用户ORM模型

# 定义DbSession：拿到数据库会话的依赖类型别名,方便其他地方直接调用
# scope="function"：依赖的收尾（commit/rollback）在「响应发出之前」执行。
# 默认是 "request"（响应发出去之后才收尾），会导致客户端拿到 201 后立即发下一个请求时
# 读不到刚写的数据（下单后马上支付 → 404）。
DbSession = Annotated[AsyncSession, Depends(get_db, scope="function")]

# 分页参数依赖函数
async def page_params(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    #默认值为1，>=1，说明
    #Query()：告诉 FastAPI，这个参数从 URL 查询参数拿（就是 `?page=2` 这种，不是请求体）
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
) -> PageParams:
    return PageParams(page=page, page_size=page_size)

# Pagination：分页参数的依赖别名
Pagination = Annotated[PageParams, Depends(page_params)]


bearer_scheme = HTTPBearer(auto_error=False, description="Bearer <access_token>")  # 定义Bearer认证方案，auto_error=False：不自动抛401，我们自己手动控制报错

#登入判断(强制登入依赖)
async def get_current_user(  # 依赖函数：从请求头提取、校验token，返回当前登录用户对象
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],  # 自动从Authorization头拿到Bearer后的token，拿不到就是None
    db: DbSession,  # 数据库异步会话，依赖注入
) -> User:  # 校验全部通过后返回User用户对象
    if credentials is None:  # 判断：请求头没有传Authorization Bearer
        raise UnauthorizedError("缺少访问令牌")  # 抛未授权异常，提示缺token
    try:
        payload = decode_token(credentials.credentials)  # 调用封装好的解码函数，解析access_token，拿到载荷payload
    except jwt.ExpiredSignatureError as exc:  # 捕获：token过期异常
        raise UnauthorizedError("访问令牌已过期") from exc  # 抛过期错误，from exc保留原始异常栈
    except jwt.InvalidTokenError as exc:  # 捕获：token格式错误、签名不对等所有无效token情况
        raise UnauthorizedError("访问令牌无效") from exc  # 抛token无效错误
    if payload.get("typ") != "access":  # 校验载荷里的typ字段，必须是access，防止拿refresh_token来访问接口
        raise UnauthorizedError("令牌类型不正确")  # 类型不对，拒绝访问
    user = await user_crud.get_by_id(db, int(payload["sub"]))  # 从payload的sub（用户id）去数据库查询用户
    if not user or user.status != UserStatus.ACTIVE:  # 判断用户不存在 / 用户被封禁禁用
        raise UnauthorizedError("用户不存在或已禁用")  # 拒绝该用户访问
    return user  # 所有校验通过，返回用户实例，给接口使用

CurrentUser = Annotated[User, Depends(get_current_user)]  # 简写别名，后面接口直接写 CurrentUser 就等于注入这个依赖


#可选登录(只判断，不报错)
async def get_optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User | None:
    """有 token 就解析，没有/无效都当游客，不报错。"""
    # 依赖注入拿到token（Bearer头），允许为空
    if credentials is None:
        return None  # 请求不带token → 返回None（游客）
    try:
        payload = decode_token(credentials.credentials)  # 解析access_token
    except jwt.InvalidTokenError:
        return None  # token格式错、过期、签名不对 → 直接游客，不抛401
    if payload.get("typ") != "access":
        return None  # 令牌类型不是access_token（比如传了refresh_token）→ 游客
    return await user_crud.get_by_id(db, int(payload["sub"])) # 根据sub查用户，查到返回User对象

OptionalUser = Annotated[User | None, Depends(get_optional_user)]
