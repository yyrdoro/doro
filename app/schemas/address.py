from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


#新增地址请求体
class AddressCreateRequest(BaseModel):
    receiver: str = Field(min_length=2, max_length=32, description="收货人")
    phone: str = Field(pattern=r"^1[3-9]\d{9}$", description="11 位手机号")
    province: str = Field(min_length=1, max_length=32,description="省")
    city: str = Field(min_length=1, max_length=32,description="市")
    district: str = Field(min_length=1, max_length=32,description="区/县")
    detail: str = Field(min_length=5, max_length=200, description="详细地址")
    is_default: bool = False


#返回给前端的地址响应模型
class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="地址主键ID")
    receiver: str = Field(description="收货人姓名")
    phone: str = Field(description="收货人手机号")
    province: str = Field(description="省份")
    city: str = Field(description="城市")
    district: str = Field(description="区/县")
    detail: str = Field(description="详细地址（街道、门牌号等）")
    is_default: bool = Field(description="是否为默认收货地址，true 默认，false 非默认")
    created_at: datetime = Field(description="地址记录创建时间")



#地址更新的请求体 Pydantic 模型
class AddressUpdateRequest(BaseModel):
    receiver: str | None = Field(None, min_length=2, max_length=32)
    phone: str | None = Field(None, pattern=r"^1[3-9]\d{9}$")
    province: str | None = Field(None, min_length=1, max_length=32)
    city: str | None = Field(None, min_length=1, max_length=32)
    district: str | None = Field(None, min_length=1, max_length=32)
    detail: str | None = Field(None, min_length=5, max_length=200)
    is_default: bool | None = None
