from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# 查询用户、返回给前端用的模型
class UserOut(BaseModel):
    # from_attributes=True：支持直接把 SQLAlchemy ORM 对象转成这个模型（重点！）
    model_config = ConfigDict(from_attributes=True)
    #`model_config` 才是 Pydantic v2 规定好的固定属性名，这个名字不能随便改。

    id: int
    username: str
    email: str | None = None  # 可以为空
    phone: str | None = None
    nickname: str | None = None
    avatar: str | None = None
    bio: str | None = None
    status: str
    created_at: datetime


# 用户修改个人资料的请求体（入参）
class UserUpdateRequest(BaseModel):
    # None 代表不传这个字段就不更新；Field 加校验
    nickname: str | None = Field(None, max_length=32)  # 最多32个字
    avatar: str | None = Field(None, max_length=255)  # 头像链接长度限制
    bio: str | None = Field(None, max_length=200)  # 简介最多200字


