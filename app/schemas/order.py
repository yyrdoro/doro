from datetime import datetime

from pydantic import BaseModel, Field


#下单接口的请求体（入参 Schema）
class OrderCreateRequest(BaseModel):
    item_id: int = Field(gt=0, description="要购买的商品ID")
    address_id: int = Field(gt=0, description="收货地址ID")

#下单成功之后返回给前端的出参 Schema
class OrderCreateOut(BaseModel):
    id: int = Field(description="订单自增主键")
    order_no: str = Field(description="业务订单号，对外展示")
    status: str = Field(description="订单状态，例如 pending(待支付)、paid(已支付)、closed(已关闭)")
    amount: str = Field(description="订单金额，字符串格式，避免前端浮点数精度丢失")
    expire_at: datetime | None = Field(default=None, description="订单过期时间，未支付超时自动关闭，无过期则为null")


#订单列表返回模型
class OrderListItemOut(BaseModel):
    id: int = Field(description="订单ID")
    order_no: str = Field(description="订单编号（业务单号）")
    status: str = Field(description="订单状态")
    amount: str = Field(description="订单金额，字符串避免浮点精度丢失")
    item_title: str | None = Field(default=None, description="商品标题")
    item_image: str | None = Field(default=None, description="商品图片链接")
    expire_at: datetime | None = Field(default=None, description="订单过期时间")
    tracking_no: str | None = Field(default=None, description="物流单号")
    created_at: datetime = Field(description="订单创建时间")



#订单详情对外输出模型
class OrderDetailOut(BaseModel):
    id: int = Field(description="订单主键ID")
    order_no: str = Field(description="业务订单编号")
    status: str = Field(description="订单状态")
    amount: str = Field(description="订单金额，字符串类型防止Decimal浮点精度丢失")
    item_id: int = Field(description="商品ID")
    item_snapshot: dict = Field(description="下单时商品信息快照，保存当时商品标题、图片、描述等，商品修改后订单展示不受影响")
    buyer_id: int = Field(description="买家用户ID")
    seller_id: int = Field(description="卖家用户ID")
    expire_at: datetime | None = Field(default=None, description="订单过期时间（未付款超时自动取消）")
    paid_at: datetime | None = Field(default=None, description="付款时间")
    shipped_at: datetime | None = Field(default=None, description="卖家发货时间")
    completed_at: datetime | None = Field(default=None, description="订单完成时间")
    cancelled_at: datetime | None = Field(default=None, description="订单取消时间")
    cancel_reason: str | None = Field(default=None, description="取消原因")
    created_at: datetime = Field(description="订单创建时间")
    address_snapshot: dict | None = None
    tracking_no: str | None = Field(default=None, description="物流单号")

#取消订单的入参模型
class OrderCancelRequest(BaseModel):
    reason: str | None = Field(None, max_length=200, description="取消原因")


#发货入参：可填物流单号（不填也能发货）
class OrderShipRequest(BaseModel):
    tracking_no: str | None = Field(None, max_length=64, description="物流单号")


