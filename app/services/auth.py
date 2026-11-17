from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings  # 项目配置，比如刷新token过期天数
from app.core.exceptions import BadRequestError, ConflictError, UnauthorizedError  # 自定义异常：冲突、未授权
from app.core.security import (
    create_access_token,  # 生成短期access_token
    hash_password,  # 密码哈希
    new_refresh_token,  # 生成refresh明文 + sha256哈希后的串
    sha256,
    verify_password,  # 校验密码
)
from app.crud import user as user_crud  # 导入刚才写的用户crud函数
from app.models.enums import UserStatus  # 用户状态枚举：正常/禁用等
from app.models.user import RefreshToken, User, Wallet  # 数据库模型
from app.schemas.auth import RegisterRequest, TokenPair  # pydantic入参、返回结构


# 内部工具函数：给用户签发一对令牌（access + refresh）
async def _issue_tokens(
    db: AsyncSession, user: User, *, ip: str | None = None, ua: str | None = None
) -> TokenPair:
    # 生成access_token，同时拿到过期秒数
    access, expires_in = create_access_token(user.id)
    # raw_refresh：明文refresh_token 返回给前端；hashed：哈希值存数据库
    raw_refresh, hashed = new_refresh_token()
    # 新增一条刷新令牌记录到数据库
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hashed,
            # 过期时间：当前时间 + 配置里的天数
            expires_at=datetime.now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            created_at=datetime.now(),
            ip=ip,  # 记录登录ip，方便追溯
            user_agent=(ua or "")[:255] or None, # 浏览器/设备信息，截断防止超长
        )
    )
    await db.flush() # 刷入缓冲区，不commit，交给外层统一事务提交
    # 返回给前端的token结构体：access、明文refresh、access有效期
    return TokenPair(access_token=access, refresh_token=raw_refresh, expires_in=expires_in)


# 注册业务逻辑
async def register(
    db: AsyncSession, data: RegisterRequest, *, ip: str | None = None, ua: str | None = None
) -> tuple[User, TokenPair]:
    # 校验用户名是否已存在
    if await user_crud.exists_username(db, data.username):
        raise ConflictError("用户名已被占用")
    # 校验邮箱是否已注册
    if await user_crud.exists_email(db, data.email):
        raise ConflictError("邮箱已被注册")
    # 调用crud创建用户，拿到带id的user对象
    user = await user_crud.create(
        db,
        username=data.username,
        password_hash=hash_password(data.password), # 密码先哈希再入库
        email=data.email,
        nickname=data.nickname,
    )
    # 注册即开户：同步创建钱包记录
    # ✅ 重点：user 和 wallet 在同一个db事务里，一个失败全部回滚
    db.add(Wallet(user_id=user.id))
    await db.flush()
    # 给新用户直接下发token，注册完自动登录
    tokens = await _issue_tokens(db, user, ip=ip, ua=ua)
    # 返回用户对象 + 令牌对给上层接口
    return user, tokens


# 登录业务逻辑
async def login(
    db: AsyncSession, username: str, password: str, *, ip: str | None = None, ua: str | None = None
) -> tuple[User, TokenPair]:
    # 根据用户名查用户
    user = await user_crud.get_by_username(db, username)
    # 校验用户存在 + 密码匹配；不区分“账号不存在”和“密码错”，防止账号爆破探测
    if not user or not verify_password(password, user.password_hash):
        raise UnauthorizedError("用户名或密码错误")
    # 判断账号状态，禁用账号不让登录
    if user.status != UserStatus.ACTIVE:
        raise UnauthorizedError("账号已被禁用")
    # 更新最后登录时间
    await user_crud.update_last_login(db, user, datetime.now())
    # 签发新token
    tokens = await _issue_tokens(db, user, ip=ip, ua=ua)
    return user, tokens


async def refresh(
    db: AsyncSession, raw_token: str, *, ip: str | None = None, ua: str | None = None
) -> TokenPair:
    # 定义异步刷新令牌函数，接收db会话、前端传的原始refresh_token，ip和ua是可选关键字参数，返回access+refresh令牌对
    # 根据前端传来的原始refresh_token做sha256哈希，去RefreshToken表匹配记录，拿到单条ORM对象，找不到返回None
    token = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(raw_token)))
    if not token or token.revoked_at is not None:  # 判断：没查到记录 或者 该令牌已经被撤销
        raise UnauthorizedError("刷新令牌无效")  # 抛出未授权异常，交给全局异常处理器返回错误给前端
    if token.expires_at < datetime.now():  # 判断：令牌过期时间小于当前时间，代表已经过期
        raise UnauthorizedError("刷新令牌已过期")  # 抛出异常，拒绝刷新
    user = await user_crud.get_by_id(db, token.user_id)  # 用refresh记录里保存的user_id去查询对应的用户信息
    if not user or user.status != UserStatus.ACTIVE:  # 判断：用户不存在，或者用户状态不是激活（被封禁/冻结）
        raise UnauthorizedError("用户不存在或已禁用")  # 抛出异常，禁止刷新token
    # 轮换：旧令牌立刻作废，防止被重复使用
    token.revoked_at = datetime.now()  # 给当前这个旧refresh_token打上撤销时间，让它之后不能再用来刷新
    await db.flush()  # 把上面的修改写入事务缓冲区，暂不提交，等待上层commit才真正存库
    return await _issue_tokens(db, user, ip=ip, ua=ua)  # 调用生成令牌函数，生成新access、refresh并返回

async def logout(db: AsyncSession, raw_token: str) -> None:  # 异步登出函数，接收db会话、前端传的原始refresh_token，无返回值
    # 将前端传入的原始refresh_token哈希后，查询数据库对应的刷新令牌记录
    token = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(raw_token)))
    if not token:  # 如果数据库里没有找到这条refresh_token记录
        raise BadRequestError("刷新令牌不存在")  # 抛出请求错误异常，返回前端提示
    if token.revoked_at is None:  # 判断：该令牌还没有被撤销过
        token.revoked_at = datetime.now()  # 给令牌打上撤销时间，标记作废
        await db.flush()  # 将撤销操作刷入事务缓冲区，等待commit持久化

