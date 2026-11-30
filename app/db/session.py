from collections.abc import AsyncIterator

# AsyncIterator：异步迭代器，就是这个函数用yield，返回异步生成器，给Depends做类型注解
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# create_async_engine：创建异步数据库引擎
# async_sessionmaker：session工厂，用来生产AsyncSession
# AsyncSession：异步会话类
from app.core.config import settings

# 从你settings里面读取配置，就是你.env里面的 DATABASE_URL、DB_ECHO 这些
engine = create_async_engine(
    settings.DATABASE_URL,# 数据库连接串 mysql+aiomysql://xxx
    connect_args={"init_command": "SET time_zone = '+00:00'"},# 强制会话时区为 UTC：这样数据库的 NOW() / func.now() 与 Python 的 utcnow() 一致
    echo=settings.DB_ECHO,     # 打印SQL日志，开发开true，生产false
    pool_size=settings.DB_POOL_SIZE,      # 连接池常驻连接数量
    max_overflow=settings.DB_MAX_OVERFLOW, # 超出pool_size之后，临时额外最多开多少连接
    pool_pre_ping=True,        # 拿连接之前先ping一下数据库，防止拿到已经断开的死连接
    pool_recycle=3600,         # 连接1小时强制回收重建，避免数据库侧长时间闲置断开
)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
# async_sessionmaker：工厂函数
# bind=engine：绑定这个引擎
# class_=AsyncSession：生产出来的是 AsyncSession
# expire_on_commit=False 【重点！】
# 默认commit之后，session里面的模型对象会变成过期，再访问属性会重新查库；设为False，提交后对象数据还保留，日常开发很常用
async def get_db() -> AsyncIterator[AsyncSession]:
    # 返回类型是异步迭代器，因为里面用了 yield，FastAPI Depends 原生支持这种写法
    async with SessionLocal() as session:
        # async with 自动：进入拿到session，结束自动关闭session、归还连接到连接池
        try:
            yield session
            # yield 就是把session交给路由接口使用
            # 👉 这里是分水岭：
            # 路由里面的所有业务代码（查库、add、修改模型）都在 yield 期间执行
        except Exception:
            # 只要路由里面抛出异常：回滚事务，然后继续把异常往上抛
            await session.rollback()
            raise
        else:
            # 没有异常，正常走完路由：自动commit提交事务
            await session.commit()

