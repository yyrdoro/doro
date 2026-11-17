import logging  # 日志模块，用来输出访问日志
import time  # 时间模块，用于统计接口耗时
import uuid  # 生成唯一ID，用来生成request-id

from starlette.middleware.base import BaseHTTPMiddleware  # Starlette基础中间件基类，FastAPI底层就是Starlette
from starlette.requests import Request  # 请求对象类型注解

from app.core.logging import request_id_ctx  # 上下文变量（contextvar），用来在整个请求链路传递request_id

access_logger = logging.getLogger("access")  # 获取名为access的日志记录器，专门打印接口访问日志

class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 优先从请求头拿X-Request-ID（前端/网关传的追踪ID）；没有就自己生成16位uuid串
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        # 把rid存入上下文变量，同一次请求里所有日志都能拿到这个request_id；返回token用于后续重置
        token = request_id_ctx.set(rid)
        # 记录请求开始时刻，perf_counter精度很高，适合算耗时
        start = time.perf_counter()
        try:
            # 把请求交给后面的路由、其他中间件处理，等待拿到响应
            response = await call_next(request)
        finally:
            # 【非常关键】无论请求成功、报错、抛异常，finally都会执行
            # 重置上下文，防止不同请求之间request_id串号污染
            request_id_ctx.reset(token)
            #reset (token) = 把这个上下文变量恢复成 set 之前的老样子，清理干净，防止串数据
        # 计算耗时：结束时间 - 开始时间 → 秒，乘以1000转为毫秒，保留小数
        cost_ms = (time.perf_counter() - start) * 1000
        # 在响应头带回X-Request-ID，前端可以拿到这个追踪号，方便查日志排错
        response.headers["X-Request-ID"] = rid
        # 打印访问日志：方法 路径 → 状态码 耗时ms
        access_logger.info(
            "%s %s -> %s %.1fms", request.method, request.url.path, response.status_code, cost_ms
        )
        # 返回响应给前端
        return response
