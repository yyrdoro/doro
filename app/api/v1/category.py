from fastapi import APIRouter

from app.api.deps import DbSession
from app.core.responses import ok
from app.crud import category as category_crud
from app.schemas.category import CategoryOut

router = APIRouter(prefix="/categories", tags=["分类"])


@router.get("", summary="分类列表")
async def list_categories(db: DbSession):
    rows = await category_crud.list_categories(db)
    return ok([CategoryOut.model_validate(c) for c in rows])
"""  data": [
        {"id":1,"name":"数码"...},
        {"id":2,"name":"书籍"...},
        {"id":3,"name":"游戏"...}
    ]
"""