from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# 查询用户、返回给前端用的模型
class UserOut(BaseModel):
    # from_attributes=True：支持直接把 SQLAlchemy ORM 对象转成这个模型（重点！）
    model_config = ConfigDict(from_attributes=True)
    #`model_config` 才是 Pydantic v2 规定好的固定属性名，这个名字不能随便改。

    id: int = Field(description="用户唯一主键ID")
    username: str = Field(description="用户名，登录账号，不可重复")
    email: str | None = Field(default=None, description="邮箱，可选，可以为空")
    phone: str | None = Field(default=None, description="手机号，可选，可以为空")
    nickname: str | None = Field(default=None, description="用户昵称，展示用名称")
    avatar: str | None = Field(default=None, description="头像图片链接地址")
    bio: str | None = Field(default=None, description="个人简介")
    status: str = Field(description="用户状态，枚举：正常、禁用等")
    created_at: datetime = Field(description="账号创建时间")


# 用户修改个人资料的请求体（入参）
class UserUpdateRequest(BaseModel):
    # None 代表不传这个字段就不更新；Field 加校验
    nickname: str | None = Field(None, max_length=32, description="昵称")   # 最多32个字
    avatar: str | None = Field(None, max_length=255, description="头像URL") # 头像链接长度限制
    bio: str | None = Field(None, max_length=200, description="个人简介")    # 简介最多200字


