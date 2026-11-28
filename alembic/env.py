# 导入asyncio，用来运行异步数据库迁移（因为你的项目是异步SQLAlchemy）
import asyncio

# 日志配置模块，读取alembic.ini里的日志设置
from logging.config import fileConfig

# 连接池，这里后面用NullPool（不缓存连接）
from sqlalchemy import pool

# 异步引擎构造器，专门给async sqlalchemy用
from sqlalchemy.ext.asyncio import async_engine_from_config

# 【重点】导入app.models包， noqa:F401 意思是告诉linter不要报“导入了没使用”警告
# 虽然代码里没有直接使用里面的类，但是导入这个包的时候，所有模型类会被加载、注册到Base.metadata
# 只有注册进去，alembic autogenerate才能识别到所有表、字段、索引、联合唯一约束
import app.models  # noqa: F401

# alembic上下文对象，迁移的核心控制器
from alembic import context

# 从项目配置对象settings拿数据库地址（pydantic-settings方案，不是直接读.env，是封装过的）
from app.core.config import settings

# 导入Base基类，所有ORM模型都继承它，metadata存着全部表结构信息
from app.db.base import Base

# 拿到alembic的配置对象，对应alembic.ini
config = context.config

# ✅ 把settings里的数据库url塞给alembic配置
# 这就是为什么ini里面可以注释掉sqlalchemy.url，在这里动态赋值
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# 如果ini配置文件存在，加载ini里面的日志配置
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 告诉alembic：对比表结构的时候，以Base.metadata里面记录的模型结构为准
# autogenerate 就是拿这个 metadata 和数据库真实表做diff
target_metadata = Base.metadata


# ========== 离线模式：不连接真实数据库，只生成sql脚本（很少用） ==========
def run_migrations_offline() -> None:
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        # compare_type=True：开启字段类型对比，比如Integer/BigInteger变更能识别出来
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations() 


# 同步执行迁移的内层函数，async的连接必须调用 run_sync 跑同步迁移逻辑
def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        # compare_server_default=True：识别字段默认值变更，比如DEFAULT now()
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# 异步迁移主逻辑：创建异步引擎、异步连接，在连接上同步执行迁移
async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        # NullPool：迁移用完就释放连接，不放进连接池，迁移场景标准写法
        poolclass=pool.NullPool,
    )
    # 获取异步数据库连接
    async with connectable.connect() as connection:
        # 异步连接里面，用run_sync执行同步的迁移函数do_run_migrations
        await connection.run_sync(do_run_migrations)
    # 销毁引擎，释放资源
    await connectable.dispose()


# alembic在线模式入口：alembic本身的入口函数是同步的，所以用asyncio.run启动异步函数
def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


# 判断是离线模式还是在线模式
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
