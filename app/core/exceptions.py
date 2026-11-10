# 导入logging日志模块，用来打印异常日志（500未知错误时记录堆栈）
import logging

# 导入FastAPI核心类、Request请求对象
from fastapi import FastAPI, Request

# jsonable_encoder：把pydantic错误对象转成可以序列化进json的普通dict
from fastapi.encoders import jsonable_encoder

# RequestValidationError：FastAPI自带的【参数校验异常】（请求参数不对、类型错）
from fastapi.exceptions import RequestValidationError

# JSONResponse：返回json格式响应
from fastapi.responses import JSONResponse

# starlette的HTTPException，FastAPI抛的HTTP异常底层就是它
from starlette.exceptions import HTTPException as StarletteHTTPException

# 拿到当前这个py文件对应的logger实例，日志会带上这个文件名字，方便排查
logger = logging.getLogger(__name__)

# 统一业务错误码常量，和http状态码区分开
# http状态码是给浏览器/网关看的；这个code是给前端解析的业务码
class ErrorCode:
    OK = 0                  # 成功
    BAD_REQUEST = 40000     # 错误请求
    UNAUTHORIZED = 40100    # 未登录/token失效
    FORBIDDEN = 40300       # 权限不足，登录了也不能访问
    NOT_FOUND = 40400       # 资源不存在
    CONFLICT = 40900        # 冲突，比如重复注册
    VALIDATION = 42200      # 参数校验失败
    TOO_MANY_REQUESTS = 42900 # 请求限流
    INTERNAL = 50000        # 服务内部异常

# 自定义业务异常基类，以后所有业务报错都抛这个类或者它的子类
class AppError(Exception):
    # 默认HTTP状态码
    status_code: int = 400
    # 默认业务错误码
    code: int = ErrorCode.BAD_REQUEST

    # 构造函数
    # message：给前端看的错误文字
    # code、status_code 放在*后面，代表必须用关键字传参，不能位置传
    def __init__(self, message: str, *, code: int | None = None, status_code: int | None = None):
        #`*` 是仅限关键字参数分隔符 `*` 前面的参数：可以位置传参，`*` 后面的参数只能用关键字传参，不能直接裸着传值 
        self.message = message
        # 如果调用的时候传了code，就用传入的；否则用类上面定义的默认code
        self.code = self.code if code is None else code
        # status_code同理，传了就覆盖，不传用类默认
        self.status_code = self.status_code if status_code is None else status_code
        # 调用父类Exception的构造，保证python原生异常机制正常工作
        super().__init__(message)

# 下面是细分业务异常子类：继承AppError，直接写死对应的状态码+业务码
# 使用的时候：raise BadRequestError("参数不对")，不用每次传code/status_code
class BadRequestError(AppError):
    status_code = 400
    code = ErrorCode.BAD_REQUEST

class UnauthorizedError(AppError):
    status_code = 401
    code = ErrorCode.UNAUTHORIZED

class ForbiddenError(AppError):
    status_code = 403
    code = ErrorCode.FORBIDDEN

class NotFoundError(AppError):
    status_code = 404
    code = ErrorCode.NOT_FOUND

class ConflictError(AppError):
    status_code = 409
    code = ErrorCode.CONFLICT

# 包装统一返回体工具函数
# 所有错误接口返回格式统一： {code, message, data}
def _envelope(code: int, message: str, data=None) -> dict:
    return {"code": code, "message": message, "data": data}

# ---------------------- 异常处理器 handler ----------------------
# 捕获我们自己抛的 AppError 业务异常
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_envelope(exc.code, exc.message)
    )

# 捕获原生 StarletteHTTPException（比如fastapi自带的HTTPException）
async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        # 简单规则：http状态码*100作为业务码，detail作为提示文字
        content=_envelope(exc.status_code * 100, str(exc.detail)),
    )

# 捕获参数校验异常 RequestValidationError
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        # 固定业务码42200，提示文字“参数校验失败”，errors详情塞到data里给前端看
        content=_envelope(ErrorCode.VALIDATION, "参数校验失败", jsonable_encoder(exc.errors())),
    )

# 兜底处理器：捕获上面所有handler没抓到的、其他所有Exception（未知异常、bug）
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # logger.exception 会自动打印异常堆栈！非常关键，方便后端查bug
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    # 对外只返回友好提示，不把堆栈暴露给前端
    return JSONResponse(status_code=500, content=_envelope(ErrorCode.INTERNAL, "服务器内部错误"))

# 注册所有异常处理器到app上，项目启动时调用这个函数
def register_exception_handlers(app: FastAPI) -> None:
    # ⚠️ 注册顺序很重要！越具体的异常放前面，越宽泛放后面
    # 匹配规则：先匹配到哪个handler，就用哪个
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    # Exception是所有异常的父类，必须放最后，作为兜底
    app.add_exception_handler(Exception, unhandled_error_handler)
