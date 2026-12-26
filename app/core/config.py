from functools import lru_cache

# 导入lru_cache装饰器，用来做函数结果缓存，避免重复实例化配置
from typing import Literal

# 导入Literal类型，用来限定变量只能取指定的几个值，做类型校验
from pydantic import Field, computed_field, field_validator

# Field：给字段附加配置；computed_field：声明计算字段
from pydantic_settings import BaseSettings, SettingsConfigDict

# BaseSettings是pydantic-settings的配置基类，用来读取.env；SettingsConfigDict用于配置读取行为

class Settings(BaseSettings):  # 定义配置类，继承BaseSettings，自动读取环境变量/.env文件
    # 配置读取规则：指定.env文件路径、编码，extra="ignore"代表忽略.env里未定义的多余变量，不报错
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "secondhand-market"  # 项目名称，接口文档等地方展示用
    ENV: Literal["dev", "test", "prod"] = "dev"  # 运行环境，只能是dev开发/test测试/prod生产，默认dev
    DEBUG: bool = True  # 调试开关，True时FastAPI会展示详细报错堆栈，生产环境必须关闭
    API_V1_PREFIX: str = "/api/v1"  # 接口统一前缀，用来区分版本，所有v1接口都会带上这个前缀
    # 不在代码里写默认连接串：必须由 .env 或环境变量提供（避免口令进 git）
    DATABASE_URL: str = ""  # 异步数据库连接串，aiomysql驱动，连接本地mysql的开发库
    DB_ECHO: bool = False  # 是否打印SQL语句，开发可以改成True看执行的SQL，生产关掉
    DB_POOL_SIZE: int = 10  # 数据库连接池常驻连接数量，控制同时保持的连接数
    DB_MAX_OVERFLOW: int = 20  # 连接池额外临时扩容最大连接数，流量高峰临时新增
    JWT_SECRET: str = ""  # JWT签名密钥，必须由 .env 或环境变量提供，生产用随机长字符串
    JWT_ALGORITHM: str = "HS256"  # JWT加密算法，HS256是对称加密算法
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15  # 访问令牌有效期，单位分钟，过期需要刷新token
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14  # 刷新令牌有效期，单位天，用来重新获取access_token
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])  # 跨域允许的前端地址，default_factory延迟初始化，避免定义时就实例化
    AUTO_CANCEL_ENABLED: bool = True  # 是否随服务启动"超时未支付自动取消"后台任务
    AUTO_CANCEL_INTERVAL_SECONDS: int = 300  # 自动取消任务的轮询间隔（秒），默认 5 分钟
    AI_ENABLED: bool = False   # ai的开关

    @field_validator("DATABASE_URL", "JWT_SECRET")
    @classmethod
    def _require_secret(cls, value: str, info):
        if not value:
            raise ValueError(
                f"{info.field_name} 未配置：请复制 .env.example 为 .env 并填写，"
                "或设置同名环境变量"
            )
        return value

    @computed_field  # 标记为计算字段，序列化导出配置时也会带上这个字段
    @property  # 做成属性，调用不用加括号，像settings.is_prod这样访问
    def is_prod(self) -> bool:
        return self.ENV == "prod"  # 判断当前环境是不是生产环境，返回布尔值

@lru_cache  # 缓存这个函数的返回结果，保证全局只实例化一次Settings（单例）
def get_settings() -> Settings:
    return Settings()  # 实例化配置对象，自动加载.env的配置

settings = get_settings()   # 全局导出配置实例，项目其他地方直接import settings使用
