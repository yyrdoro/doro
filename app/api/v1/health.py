# 导入APIRouter，用来创建路由对象，写接口
from fastapi import APIRouter

# 导入text，作用：可以写原生SQL语句给SQLAlchemy执行
from sqlalchemy import text

# 导入DbSession，就是咱们刚才说的Annotated封装好的依赖，等价 AsyncSession + Depends(get_db)
from app.api.deps import DbSession

# 创建路由实例，tags=["系统"]：在swagger接口文档里，这个接口归类到【系统】分组
router = APIRouter(tags=["系统"])

# 注册GET接口，路径是 /healthz；summary是文档上显示的简短标题：健康检查
@router.get("/healthz", summary="健康检查")
# 定义异步接口函数，db参数类型是DbSession → FastAPI自动注入数据库会话
async def healthz(db: DbSession):
    # 执行一句很轻的原生SQL SELECT 1，作用测试数据库能不能连通
    # 如果数据库断连，这一行会抛出异常，接口直接返回500，代表不健康
    await db.execute(text("SELECT 1"))
    #`text(...)` 的作用：把字符串包装成 SQLAlchemy 能识别的原生 SQL 对象。

    # 数据库连通成功，返回统一格式的json响应，告诉监控/网关服务健康
    return {"code": 0, "message": "ok", "data": {"status": "healthy"}}
