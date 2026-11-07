from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDeleteMixin, TimestampMixin
from app.models.enums import ItemCondition, ItemStatus


#分类表 Category
#用于存放商品分类，支持无限级父子分类，用于给二手商品归类
class Category(Base,TimestampMixin):
    __tablename__ = "category"
    id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    name:Mapped[str]=mapped_column(String(32),unique=True,nullable=False,comment='分类名')
    parent_id:Mapped[int|None]=mapped_column(Integer,ForeignKey("category.id",ondelete="SET NULL"),comment='父分类ID')
    #**ondelete="SET NULL"**：
    #当**父表这条分类被删掉的时候** 子表里面这条记录的 `parent_id` 自动变成 `NULL`
    icon:Mapped[str|None]=mapped_column(String(255),comment='图标地址')
    sort_order:Mapped[int]=mapped_column(Integer,nullable=False,default=0,comment='排序号')


#商品表 Item
#存储二手商品主体信息，包含价格、成色、状态、浏览收藏数、乐观锁版本号等核心字段
class Item(Base,TimestampMixin,SoftDeleteMixin):
    __tablename__ = "item"
    __table_args__ = (
        Index("ix_item_browse","status","category_id","publish_at"),
        Index("ix_item_seller","seller_id","status"),
        #索引**永远属于单张表**，索引只能放一张表里面的字段，不存在跨表索引。"ix_"是索引自己的名字,后面的是这张表里的字段。
    )
    id:Mapped[int]=mapped_column(BigInteger,primary_key=True,autoincrement=True)
    seller_id:Mapped[int]=mapped_column(BigInteger,ForeignKey("user.id",ondelete="CASCADE"),nullable=False,comment='卖家id')
    category_id:Mapped[int]=mapped_column(Integer,ForeignKey("category.id",ondelete="RESTRICT"),nullable=False,comment='分类id')
    title:Mapped[str]=mapped_column(String(120),nullable=False,comment='标题')
    description:Mapped[str|None]=mapped_column(Text,comment='商品描述')
    price:Mapped[Decimal]=mapped_column(Numeric(12,2),nullable=False,comment='售价')
    #对应 MySQL 的 `DECIMAL(12,2)`，专门用来存**金额**
    #第一个数字 **12**：总有效数字长度（整数位 + 小数位加起来一共最多 12 位）
    #第二个数字 **2** 保留 2 位小数（分）
    original_price:Mapped[Decimal|None]=mapped_column(Numeric(12,2),comment='原价')
    condition_level:Mapped[str]=mapped_column(String(16),nullable=False,default=ItemCondition.GOOD,comment='商品成色')
    status:Mapped[str]=mapped_column(String(16),nullable=False,default=ItemStatus.ON_SALE,comment='商品状态')
    stock:Mapped[int]=mapped_column(Integer,nullable=False,default=1,comment='库存')
    cover_image:Mapped[str|None]=mapped_column(String(255),comment='封面图')
    view_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    favorite_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False, comment="乐观锁版本号")
    publish_at: Mapped[datetime | None] = mapped_column(DateTime, comment="上架时间")


    #商品图片表 ItemImage
    #保存商品的多张图片地址，和商品一对多关系，sort_order控制图片展示顺序
class ItemImage(Base):
    __tablename__ = "item_image"
    __table_args__ = (Index("ix_item_image_item", "item_id", "sort_order"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("item.id", ondelete="CASCADE"), nullable=False)
    url: Mapped[str] = mapped_column(String(255), nullable=False)
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0", nullable=False)

    #收藏表 Favorite
    #记录用户收藏的商品，联合唯一约束防止同一个用户重复收藏同一个商品
class Favorite(Base):
    __tablename__ = "favorite"
    __table_args__ = (UniqueConstraint("user_id", "item_id", name="uq_favorite_user_item"),)
    # `UniqueConstraint` 联合唯一约束
    #作用：**一组字段组合起来不能重复**，不是单个字段，是多个字段合起来唯一。（一个用户只能收藏这个商品一次）
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("item.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, comment="收藏时间")


