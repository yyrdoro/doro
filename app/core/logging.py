import json  # 导入json模块，用来把日志字典序列化为json字符串
import logging  # Python标准日志库，用来统一输出程序日志
import sys  # 导入sys，用来获取标准输出流stdout
from contextvars import ContextVar  # 上下文变量，在异步请求里安全保存单请求独立数据（async场景不会串数据）

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")  # 定义上下文变量，用来存放当前请求的request_id，默认值是"-"

class RequestIdFilter(logging.Filter):  # 自定义日志过滤器类，继承logging的过滤器基类
    def filter(self, record: logging.LogRecord) -> bool:  # 过滤器必须实现的方法，每条日志记录都会经过这个函数
        record.request_id = request_id_ctx.get()  # 从上下文取出当前请求id，挂载到这条日志记录对象上
        return True  # 返回True代表这条日志放行、允许输出；返回False就丢弃这条日志

class JsonFormatter(logging.Formatter):  # 自定义日志格式化器，用来把日志输出成JSON格式，方便日志收集工具解析
    def format(self, record: logging.LogRecord) -> str:  # 格式化核心方法，输入日志record，返回最终要打印的字符串
        payload = {  # 组装json日志的字段
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),  # 日志时间，ISO格式
            "level": record.levelname,  # 日志级别名称：INFO/ERROR/WARNING等
            "logger": record.name,  # 日志器名称，区分是哪个模块打的日志
            "request_id": getattr(record, "request_id", "-"),  # 读取日志上挂载的request_id，没有就用"-"兜底
            "message": record.getMessage(),  # 日志的正文消息
        }
        if record.exc_info:  # 判断这条日志是否附带异常报错信息（堆栈）
            payload["exc_info"] = self.formatException(record.exc_info)  # 把异常堆栈信息格式化，放进json
        return json.dumps(payload, ensure_ascii=False)  # 字典转json字符串，ensure_ascii=False保证中文不乱码

def setup_logging(json_output: bool = False) -> None:  # 日志初始化函数，json_output控制是否输出json格式日志，默认关闭（普通文本）
    handler = logging.StreamHandler(sys.stdout)  # 创建输出处理器，日志打印到控制台标准输出stdout
    handler.addFilter(RequestIdFilter())  # 给这个输出处理器挂上我们上面写的request_id过滤器，每条日志自动带上请求id
    if json_output:  # 判断开关：是否开启json格式日志
        handler.setFormatter(JsonFormatter())  # 使用自定义json格式化器
    else:  # 不开启json，走人类可读的文本格式
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s: %(message)s",  # 文本日志模板：时间｜级别｜请求id｜日志器名｜消息
                "%H:%M:%S",  # 文本日志里时间的格式，只显示时分秒
            )
        )
    root = logging.getLogger()  # 获取根日志器，整个项目所有日志最终都会向上给到根日志器
    root.handlers.clear()  # 清空根日志器原来自带的处理器，避免重复打印日志（uvicorn启动会自带handler）
    root.addHandler(handler)  # 把我们配置好的处理器挂载到根日志器
    root.setLevel(logging.INFO)  # 设置全局日志级别：INFO，低于INFO（DEBUG）的日志不会输出
    for noisy in ("uvicorn.access", "aiomysql", "sqlalchemy.engine.Engine"):  # 遍历几个噪音很大的日志器（访问日志、数据库驱动、SQLAlchemy引擎）
        logging.getLogger(noisy).handlers.clear()  # 清空这些日志器自己的handler，防止重复输出
        logging.getLogger(noisy).propagate = True   # 开启向上传递，让它们的日志交给根日志器统一处理，统一带上request_id和格式
