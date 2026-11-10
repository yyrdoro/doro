# 导入泛型需要的工具、pydantic基类
from typing import Generic, TypeVar

from pydantic import BaseModel

# 定义类型变量T：代表一个占位的类型，后面使用的时候再指定是什么类型
T = TypeVar("T")

# 分页返回模型：泛型类
# Generic[T] 代表这个类支持泛型，items里面列表的元素类型由T决定
class Page(BaseModel, Generic[T]):
    # items：当前页的数据列表，列表里面每一项的类型是T。
    # T 在这里的作用：为分页模型中 items 列表指定元素的类型，提供类型校验、支撑接口文档渲染，实现分页容器模型复用。
    items: list[T]
    # total：符合条件的全部数据总条数
    total: int
    # page：当前是第几页
    page: int
    # page_size：一页展示多少条
    page_size: int
    # has_more：是否还有下一页（布尔值）
    has_more: bool

# 分页查询入参模型，接收前端传来的分页参数
class PageParams(BaseModel):
    # page，默认值1：不传页码就查第1页
    page: int = 1
    # page_size，默认值10：不传页大小，一页返回10条
    page_size: int = 10

    # @property 装饰器：把这个方法变成【属性】，调用的时候不用加()
    @property
    def offset(self) -> int:
        # 计算偏移量：跳过前面多少条数据，给数据库SQL的limit offset用
        # 公式：(当前页码 - 1) * 每页条数
        return (self.page - 1) * self.page_size
