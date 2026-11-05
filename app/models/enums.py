"""
项目枚举定义
存放系统内所有固定字符串状态、类型常量
使用 StrEnum 字符串枚举，成员可直接等价对应字符串
优势：统一管理常量、IDE自动补全、配合Pydantic做接口参数校验、自动生成OpenAPI文档
禁止在业务代码中手写对应状态字符串，统一从本文件导入枚举使用

❌ 不使用枚举的写法（容易踩坑）
# 到处手写字符串，拼错 "actve" 这种，运行时才发现bug
if user.status == "actve"
使用
if user.status == UserStatus.ACTIVE:
- IDE 自动补全、拼写检查，写错直接警告
- 全局统一，修改状态只需要改这一处
- 配合 Pydantic 模型，可以直接做参数校验，传别的值直接报错
- 存数据库存字符串，前端拿到也是字符串，前后端对齐

"""


"""
`StrEnum` 是字符串枚举：成员的值是字符串
"""
from enum import StrEnum


# 用户状态：正常激活 / 被封禁
class UserStatus(StrEnum):
    ACTIVE = "active"
    BANNED = "banned"

#商品成色：全新 / 准新 / 良好 / 一般
class ItemCondition(StrEnum):
    NEW = "new"
    LIKE_NEW = "like_new"
    GOOD = "good"
    FAIR = "fair"

#商品上架状态：在售、锁定（有人下单未付款）、已售出、下架
class ItemStatus(StrEnum):
    ON_SALE = "on_sale"
    LOCKED = "locked"
    SOLD = "sold"
    OFF_SHELF = "off_shelf"

#订单状态：待付款、待发货、已发货、已完成、已取消、已退款
class OrderStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    PENDING_SHIPMENT = "pending_shipment"
    SHIPPED = "shipped"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"

#支付状态：待支付、支付成功、支付失败、已退款
class PaymentStatus(StrEnum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    REFUNDED = "refunded"

#钱包流水类型：充值、付款、收入、退款、提现
class WalletTxType(StrEnum):
    RECHARGE = "recharge"
    PAYMENT = "payment"
    INCOME = "income"
    REFUND = "refund"
    WITHDRAW = "withdraw"

#消息通知类型：订单通知、聊天消息、系统通知
class NotificationType(StrEnum):
    ORDER = "order"
    CHAT = "chat"
    SYSTEM = "system"
