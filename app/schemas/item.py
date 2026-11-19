from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.money import money
from app.models.enums import ItemCondition


#创建商品模型类
class ItemCreateRequest(BaseModel):
    # from_attributes=True：支持直接把 SQLAlchemy ORM 对象转成这个模型（重点！）
    model_config = ConfigDict(from_attributes=True)
    # `model_config` 才是 Pydantic v2 规定好的固定属性名，这个名字不能随便改。
    title: str=Field(min_length=2,max_length=120,description="商品标题必填")
    description:str|None=Field(None,max_length=2000,description="商品详情描述")
    price:Decimal=Field(gt=0,max_digits=10,decimal_places=2,description="商品价格")
    #`max_digits=10`：总共最多 10 位数字（整数 + 小数一起）|`decimal_places=2`：固定保留 2 位小数（适合金额）
    original_price:Decimal|None=Field(default=None,gt=0,max_digits=10,decimal_places=2,description="原价")
    category_id:int=Field(gt=0,description="分类 ID")
    condition_level:ItemCondition=Field(default=ItemCondition.GOOD,description="成色等级")



class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="商品主键ID")
    title: str = Field(description="商品标题")
    description: str | None = Field(default=None, description="商品详情描述，成色、瑕疵等信息")
    price: str = Field(description="售卖价格，格式化后的金额字符串，例如 120.00")
    original_price: str | None = Field(default=None, description="商品原价，全新购入价格，可选")
    condition_level: str = Field(description="商品成色等级，如 99新、95新、9成新")
    status: str = Field(description="商品状态：上架、下架、已售出、草稿")
    stock: int = Field(description="商品库存，二手单件一般为1")
    cover_image: str | None = Field(default=None, description="商品封面图片url")
    view_count: int = Field(description="商品浏览次数")
    favorite_count: int = Field(description="商品收藏数量")
    category_id: int = Field(description="商品分类ID，关联分类表")
    seller_id: int = Field(description="卖家用户ID，关联用户表")
    publish_at: datetime | None = Field(default=None, description="上架发布时间，草稿商品可以为空")
    created_at: datetime = Field(description="商品记录创建时间")

    @field_validator("price", "original_price", mode="before")
    #@field_validator("price", "original_price")作用：同时对 `price`、`original_price` 这两个字段执行校验 / 转换逻辑。
    #`mode="before"`（重点）`before` = 在 Pydantic 做类型校验之前执行这个函数(_to_money_str),默认是 `after`
    @classmethod
    #固定写法，第一个参数是`cls`（当前这个 ItemOut 类）。
    def _to_money_str(cls, v):
        # ORM 给的是 Decimal，先转成 "1999.00"，否则 str 类型校验会失败
        return None if v is None else money(v)

#商品简要信息输出模型
class ItemBriefOut(BaseModel):
    id: int = Field(description="商品id")
    title: str = Field(description="商品标题")
    price: str = Field(description='价格，对外输出字符串格式（比如 "99.00"）')
    cover_image: str | None = Field(None, description="封面图链接，可以为空")
    category_id: int = Field(description="分类id")
    view_count: int = Field(description="浏览数量")
    favorite_count: int = Field(description="收藏数量")
    publish_at: datetime | None = Field(None, description="发布时间，可以为空")
    seller_id: int = Field(description="卖家用户id")
    seller_nickname: str | None = Field(None, description="卖家昵称，左连接查出来的，有可能为空")

    @field_validator("price", mode="before")  # 在类型转换之前执行校验/转换
    @classmethod
    def _to_money_str(cls, v):
        # 如果值是None直接返回None；否则调用money函数，把Decimal转成标准金额字符串
        return None if v is None else money(v)


class ItemDetailOut(ItemOut):
    seller_nickname: str | None = Field(default=None, description="卖家昵称")
    seller_avatar: str | None = Field(default=None, description="卖家头像链接")
    is_favorited: bool = Field(default=False, description="当前用户是否收藏该商品；游客默认false")
#复用ItemOut，组成完整商品详情


#商品更新/修改接口输入模型（前端传进来）
class ItemUpdateRequest(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=120)  # 商品标题，2~120字，可选
    description: str | None = Field(None, max_length=2000)        # 商品描述，最多2000字，可选
    price: Decimal | None = Field(None, gt=0, max_digits=12, decimal_places=2) # 售价，大于0，最多2位小数
    original_price: Decimal | None = Field(None, gt=0, max_digits=12, decimal_places=2) # 原价
    condition_level: ItemCondition | None = None # 成色枚举（全新/九成新这类）
    stock: int | None = Field(None, ge=1, le=999) # 库存 1~999


