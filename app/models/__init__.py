from app.models.interaction import Conversation, Message, Notification, Review
from app.models.item import Category, Favorite, Item, ItemImage
from app.models.order import Order, OrderStatusLog, Payment
from app.models.user import RefreshToken, User, UserAddress, Wallet, WalletTransaction

"""
1. Alembic 的原理
Alembic 会读取你项目的 `target_metadata`（就是 Base.metadata），它需要所有模型类被 Python 解释器加载、执行一遍，模型才会注册到 Base.metadata 里面。
> 只要类代码没有被 import 执行，这个表就不会出现在 metadata 里，`alembic revision --autogenerate` 就检测不到这张表，不会生成对应的迁移脚本。
流程：
1. 你在 `alembic/env.py` 里导入 `from app.db.base import Base`，拿到 `Base.metadata`
2. 如果没有导入各个 model 文件，这些模型类根本没被加载
3. metadata 是空的 / 缺表，自动迁移就失效
所以约定：在 models 包的 `__init__.py` 统一导入全部模型**，只要别的地方 `import app.models`，所有模型就一次性全部加载注册。
"""
__all__ = [
    "Category",
    "Conversation",
    "Favorite",
    "Item",
    "ItemImage",
    "Message",
    "Notification",
    "Order",
    "OrderStatusLog",
    "Payment",
    "RefreshToken",
    "Review",
    "User",
    "UserAddress",
    "Wallet",
    "WalletTransaction",
]
"""
 `__all__` 的作用
`__all__` 控制 `from app.models import *` 能导入哪些名字。
- 有 `__all__`：`from app.models import *` 只会导入列表里写的类
- 没有 `__all__`：`from xxx import *` 会导入所有不带 `_` 下划线开头的变量，容易把一些内部工具、枚举、常量乱导出来，污染命名空间
> 不是 Alembic 强制要求 `__all__`，但 `__all__` 是规范，做显式导出。
"""