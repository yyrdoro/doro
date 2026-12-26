# 导入异步上下文管理器，用来写 lifespan 生命周期
import asyncio
from contextlib import asynccontextmanager, suppress

# 导入FastAPI核心类
from fastapi import FastAPI

# 跨域中间件，解决前端浏览器跨域报错
from fastapi.middleware.cors import CORSMiddleware
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

# 导入v1版本汇总好的总路由
from app.api.v1.router import api_router
from app.core import ai_model

# 全局配置（从 .env 读取的配置项）
from app.core.config import settings

# 注册全局异常处理器，统一报错返回格式
from app.core.exceptions import register_exception_handlers

# 日志初始化函数
from app.core.logging import setup_logging

# 咱们之前讲的 RequestID 请求追踪中间件
from app.core.middleware import RequestContextMiddleware

# 数据库异步引擎（连接池）
from app.db.session import engine
from app.schemas.agent import UserIdContext
from app.services.ai.prompts import system_prompt
from app.services.ai.tools import tools

# 超时未支付订单自动取消的后台循环
from app.services.auto_cancel import run_forever


# 生命周期钩子：服务启动 / 关闭逻辑
@asynccontextmanager
async def lifespan1(app: FastAPI):
    # ===== 服务启动的时候执行 =====
    setup_logging()   # 初始化日志

    # 超时未支付自动取消：随服务启动，随服务停止
    auto_cancel_task = None
    if settings.AUTO_CANCEL_ENABLED:
        auto_cancel_task = asyncio.create_task(
            run_forever(settings.AUTO_CANCEL_INTERVAL_SECONDS)
        )

    yield             # 分水岭，卡住，服务开始接收请求
    # ===== 服务停止、退出的时候执行 =====
    if auto_cancel_task is not None:
        auto_cancel_task.cancel()
        with suppress(asyncio.CancelledError):
            await auto_cancel_task
    await engine.dispose()   # 销毁数据库连接池，释放连接



@asynccontextmanager
async def lifespan2(app: FastAPI):

    app.state.ai_agent = None   #给全局变量 `ai_agent` 先初始化为空
    #`app.state`：FastAPI 给你用来放全局共享变量的地方，整个应用生命周期都能访问

    if settings.AI_ENABLED:     #如果配置里的 `AI_ENABLED` 等于 True，才执行里面的代码。
        app.state.ai_agent = create_agent(
            model=ai_model.model,
            tools=[tools.query_my_orders],
            system_prompt=system_prompt,
            checkpointer=InMemorySaver(),
            context_schema=UserIdContext,
            name="查订单",
        )
    yield

@asynccontextmanager
async def combined_lifespan(app):
    async with lifespan1(app),lifespan2(app):
            yield


# 工厂函数：创建app实例，解耦，方便测试
def create_app() -> FastAPI:
    # 实例化FastAPI，文档标题、版本、描述，绑定lifespan生命周期
    app = FastAPI(
        title="二手交易平台 API",
        version="0.1.0",
        description="校园二手交易平台后端：商品 / 订单 / 聊天 / 钱包",
        lifespan=combined_lifespan,
    )

    # 添加中间件：【顺序很关键！后加的中间件在洋葱模型外层】
    app.add_middleware(RequestContextMiddleware) # 请求追踪，生成X-Request-ID
    app.add_middleware(
        CORSMiddleware,
        #CORSMiddleware = 跨域中间件(告诉后端,允许这个前端来访问我的接口，给浏览器返回对应的跨域响应头，让浏览器放行。)
        allow_origins=settings.CORS_ORIGINS,    # 允许哪些前端域名访问
        allow_credentials=True,                 # 允许携带cookie、凭证
        allow_methods=["*"],                    # 允许所有请求方法 GET/POST/PUT...
        allow_headers=["*"],                    # 允许所有请求头
        expose_headers=["X-Request-ID"],        # 让前端能读到响应头里的追踪ID
    )

    register_exception_handlers(app) # 挂载全局异常捕获，统一返回错误JSON
    # 挂载v1所有接口，加上统一前缀（比如 /api/v1），前缀从配置文件读取
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    #prefix=settings.API_V1_PREFIX:给这一组路由统一加上前缀 `settings.API_V1_PREFIX`，也就是 `/api/v1`。
    return app

# 生成最终app对象，uvicorn启动就是跑这个app
app = create_app()
