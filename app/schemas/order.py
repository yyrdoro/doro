from datetime import datetime

from pydantic import BaseModel, Field


#下单接口的请求体（入参 Schema）
class OrderCreateRequest(BaseModel):
    item_id: int = Field(gt=0, description="要购买的商品ID")

#下单成功之后返回给前端的出参 Schema
class OrderCreateOut(BaseModel):
    id: int = Field(description="订单自增主键")
    order_no: str = Field(description="业务订单号，对外展示")
    status: str = Field(description="订单状态，例如 pending(待支付)、paid(已支付)、closed(已关闭)")
    amount: str = Field(description="订单金额，字符串格式，避免前端浮点数精度丢失")
    expire_at: datetime | None = Field(default=None, description="订单过期时间，未支付超时自动关闭，无过期则为null")