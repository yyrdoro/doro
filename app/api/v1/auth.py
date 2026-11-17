from fastapi import APIRouter, Request

from app.api.deps import CurrentUser, DbSession
from app.core.responses import ok
from app.schemas.auth import AuthResult, LoginRequest, RefreshRequest, RegisterRequest
from app.schemas.user import UserOut
from app.services import auth as auth_service

# 路由组，前缀 /auth，文档归类到【认证】
router = APIRouter(prefix="/auth", tags=["认证"])

# 内部工具函数：提取客户端IP、UA（浏览器/设备头）
def _client(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    return ip, request.headers.get("user-agent")


@router.post("/register", summary="注册并登录")
async def register(payload: RegisterRequest, request: Request, db: DbSession):
    # 拿到ip和ua传给service，用来记录到refresh_token表里
    ip, ua = _client(request)
    # 调用业务层，执行注册逻辑，返回ORM用户对象 + token对
    user, tokens = await auth_service.register(db, payload, ip=ip, ua=ua)
    # UserOut.model_validate(user)：ORM → Pydantic脱敏模型，过滤掉password_hash等敏感字段
    # ok() 是你封装好的统一成功响应函数，返回标准json结构
    return ok(AuthResult(user=UserOut.model_validate(user), tokens=tokens), message="注册成功")


@router.post("/login", summary="登录")
async def login(payload: LoginRequest, request: Request, db: DbSession):
    ip, ua = _client(request)
    # 从payload取出用户名、密码传给service
    user, tokens = await auth_service.login(db, payload.username, payload.password, ip=ip, ua=ua)
    return ok(AuthResult(user=UserOut.model_validate(user), tokens=tokens), message="登录成功")

@router.post("/refresh", summary="刷新令牌（会轮换 refresh_token）")  # 注册POST刷新接口，接口文档标题说明：刷新后旧refresh_token失效，换新的
async def refresh(payload: RefreshRequest, request: Request, db: DbSession):  # 异步刷新接口；payload接收前端传的refresh_token；request拿到请求信息；db注入数据库会话
    ip, ua = _client(request)  # 调用内部函数，提取客户端IP和UA信息
    tokens = await auth_service.refresh(db, payload.refresh_token, ip=ip, ua=ua)  # 调用业务层刷新逻辑，传入db、前端给的refresh_token、ip、ua，拿到新的token对
    return ok(tokens, message="刷新成功")  # 统一包装返回响应，返回新access+refresh令牌，提示刷新成功

@router.post("/logout", summary="登出（作废当前 refresh_token）")  # 注册POST登出接口，说明登出是把这个refresh_token标记作废
async def logout(payload: RefreshRequest, db: DbSession):  # 异步登出接口；payload接收refresh_token；注入db会话
    await auth_service.logout(db, payload.refresh_token)  # 调用业务层登出逻辑，把该refresh_token在数据库标记撤销
    return ok(None, message="已登出")  # 返回统一成功响应，没有返回数据，提示已登出

@router.get("/me", summary="当前登录用户")  # 注册GET接口，用来获取当前登录用户信息
async def me(user: CurrentUser):  # 注入CurrentUser依赖：自动校验access_token、查询用户，校验失败直接拦截
    return ok(UserOut.model_validate(user))  # 把数据库User ORM对象，转为UserOut序列化模型（脱敏），统一格式返回
