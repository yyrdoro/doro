from fastapi import APIRouter, Request

from app.api.deps import DbSession
from app.core.responses import ok
from app.schemas.auth import AuthResult, LoginRequest, RegisterRequest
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
