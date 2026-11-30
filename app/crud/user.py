from datetime import datetime  # 导入时间类，用于更新登录时间
from typing import cast

from sqlalchemy import select, update  # 导入sqlalchemy查询构造器
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession  # 异步数据库会话类型

from app.core.time import utcnow
from app.models.user import RefreshToken, User  # 导入用户数据库模型


# 根据id查询单个用户，软删除的数据不查出来
async def get_by_id(db: AsyncSession, user_id: int) -> User | None:
    # select(User) 查询用户表；where条件：id匹配 + deleted_at为空（未删除）
    # scalar：拿到第一条结果，没有则返回None
    return await db.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)))


# 根据用户名查询用户，忽略已软删除记录
async def get_by_username(db: AsyncSession, username: str) -> User | None:
    return await db.scalar(select(User).where(User.username == username, User.deleted_at.is_(None)))


# 判断用户名是否已经存在（只查有没有，不拿完整用户对象，性能更好）
async def exists_username(db: AsyncSession, username: str) -> bool:
    # 只查询id，查到id代表存在；is not None转成布尔
    return (await db.scalar(select(User.id).where(User.username == username))) is not None


# 判断邮箱是否已存在，邮箱为空直接返回False
async def exists_email(db: AsyncSession, email: str | None) -> bool:
    if email is None:
        return False
    return (await db.scalar(select(User.id).where(User.email == email))) is not None


# 创建新用户，* 代表后面参数必须使用关键字传参，不能按位置传
async def create(
    db: AsyncSession,
    *,
    username: str,
    password_hash: str,
    email: str | None = None,
    nickname: str | None = None,
) -> User:
    # 实例化用户模型；nickname为空就用用户名顶替
    user = User(
        username=username,
        password_hash=password_hash,
        email=email,
        nickname=nickname or username,
    )
    db.add(user)  # 把用户对象加入会话，放到事务缓冲区，还没进数据库
    await db.flush()      # 刷入数据库，生成自增主键id；不commit，交给外层依赖统一提交
    await db.refresh(user) #立刻发一条 SELECT，从数据库重新拉取最新数据，覆盖内存里这个对象的值SQLAlchemy
    return user


# 更新用户最后登录时间
async def update_last_login(db: AsyncSession, user: User, when: datetime) -> None:
    user.last_login_at = when  # 直接修改模型对象属性，ORM自动识别变更
    await db.flush()  # 把修改刷到数据库缓冲区，等待统一commit


# 撤销该用户所有未撤销的 refresh token（改密踢下线）
async def revoke_all_refresh_tokens(db: AsyncSession, user_id: int) -> int:
    stmt = (
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    result = await db.execute(stmt)
    return cast(CursorResult, result).rowcount or 0  #在没有匹配行、没有更新任何数据时`rowcount`可能返回`None`,所以在None时传0
