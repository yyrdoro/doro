import re  # 导入正则模块，用于格式校验

from pydantic import BaseModel, Field, field_validator  # 导入pydantic基础组件

from app.schemas.user import UserOut  # 导入用户出参模型

USERNAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{2,31}$")  # 用户名正则：字母开头，字母/数字/下划线，总长度3~32
#`r""`：原始字符串，正则固定写法，防止 `\` 被 Python 转义
#`^`：开头，匹配字符串最前面
#`[a-zA-Z]`：第一个字符，必须是大写 / 小写英文字母 a-z 小写 A-Z大写
#`[a-zA-Z0-9_]`：后面的字符，只能是字母、数字、下划线 `_`
#`{2,31}`：后面这一段，长度最少 2 个、最多 31 个
#`$`：**结尾**，匹配字符串末尾

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")  # 简易邮箱正则，禁止空格
#`[^...]` ：否定字符集，不能是里面的字符
#+@ :必须用一个@

PASSWORD_RE = re.compile(r"^[\x21-\x7E]{8,24}$")  # 密码正则：8-24 位，只允许可见 ASCII
#`\x21-\x7E`：ASCII 可打印字符范围（! 到 ~），即字母、数字、英文符号
#  不含空格（0x20），也不含中文等非 ASCII 字符
#`{8,24}`：长度 8 到 24 位（上限是产品规则；bcrypt 的 72 字节上限在这里不可能触发）


class RegisterRequest(BaseModel):  # 注册入参模型
    username: str = Field(description="3-32 位，字母开头，仅字母数字下划线")
    password: str = Field(description="8-24 位，仅字母数字英文符号")
    email: str | None = Field(None, description="可选邮箱")
    nickname: str | None = Field(None, max_length=32)

    @field_validator("username")
    #`field_validator` 是 Pydantic v2 的装饰器，作用：给指定字段(username)，挂上自定义校验逻辑
    @classmethod
    #把这个方法变成类方法，是 field_validator 强制要求的写法.`self`：实例方法，需要先创建对象,访问对象的数据.`cls`：类方法，直接依附于类，不需要实例
    def _check_username(cls, v: str) -> str:
    #`cls`是class 的缩写，代表当前这个类本身（这里就是 `RegisterRequest`）,v 就是前端传进来的 username 的值
        if not USERNAME_RE.match(v):
            #`.match(v)`：从字符串的开头开始匹配（重点！只从头部开始比对）
            raise ValueError("用户名需 3-32 位，字母开头，仅字母数字下划线")  #ValueError:值异常
        return v

    @field_validator("password")  # 密码规则：8-24 位，且只能是可见 ASCII（禁中文、禁空格）
    @classmethod
    def _check_password(cls, v: str) -> str:
        if not PASSWORD_RE.match(v):
            raise ValueError("密码需 8-24 位，只能包含字母、数字和英文符号")
        return v

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str | None) -> str | None:
        if v is not None and not EMAIL_RE.match(v):
            raise ValueError("邮箱格式不正确")
        return v


class LoginRequest(BaseModel):  # 登录入参模型
    username: str
    password: str = Field(description="8-24 位，仅字母数字英文符号")

    @field_validator("password")  # 和注册保持同一套规则（目前没有历史用户，不存在兼容问题）
    @classmethod
    def _check_password(cls, v: str) -> str:
        if not PASSWORD_RE.match(v):
            raise ValueError("密码需 8-24 位，只能包含字母、数字和英文符号")
        return v


class TokenPair(BaseModel):  # 双token返回模型
    access_token: str  # 短期访问令牌
    refresh_token: str  # 刷新令牌
    token_type: str = "bearer"  # 鉴权头固定类型
    expires_in: int = Field(description="access_token 有效期（秒）")


class AuthResult(BaseModel):  # 登录、注册成功返回的整体结构
    user: UserOut  # 用户信息（白名单，不会泄露密码哈希）
    tokens: TokenPair

class RefreshRequest(BaseModel): #刷新令牌接口的入参
    refresh_token: str
