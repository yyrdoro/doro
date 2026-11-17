from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.schemas import PageParams
from app.db.session import get_db

# 定义DbSession：拿到数据库会话的依赖类型别名,方便其他地方直接调用
DbSession = Annotated[AsyncSession, Depends(get_db)]

# 分页参数依赖函数
async def page_params(
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    #默认值为1，>=1，说明
    #Query()：告诉 FastAPI，这个参数从 URL 查询参数拿（就是 `?page=2` 这种，不是请求体）
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
) -> PageParams:
    return PageParams(page=page, page_size=page_size)

# Pagination：分页参数的依赖别名
Pagination = Annotated[PageParams, Depends(page_params)]
