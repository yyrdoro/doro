from datetime import datetime

from pydantic import BaseModel, Field


class FavoriteItemOut(BaseModel):
    favorite_id: int = Field(description="收藏记录主键（Favorite表id）")
    favorite_time: datetime = Field(description="收藏时间")
    item_id: int = Field(description="商品id")
    title: str | None = Field(default=None, description="商品标题（关联商品表，可能为空）")
    price: str | None = Field(default=None, description="商品价格")
    cover_image: str | None = Field(default=None, description="商品封面图")
    status: str | None = Field(default=None, description="商品状态（上架/下架）")
    is_deleted: bool = Field(default=False, description="商品是否软删除")
    seller_id: int | None = Field(default=None, description="卖家id")
    seller_nickname: str | None = Field(default=None, description="卖家昵称")