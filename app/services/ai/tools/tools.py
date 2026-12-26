import json
from typing import Literal

from langchain.tools import ToolRuntime, tool

from app.crud import order as order_crud
from app.schemas.agent import UserIdContext


@tool
async def query_my_orders(
    runtime: ToolRuntime,
    role: Literal["bought", "sold"] = "bought",  #Literal:类型限定，只能传这两个字符串，别的值静态检查会报错
    status: str | None = None,
    order_no: str | None = None,
    limit: int = 5,
) -> str:
    """查询当前登录用户自己的订单。
    可通过订单号查，也可以通过目前用户id查

    role: bought=我买到的，sold=我卖出的
    status: 订单状态，可选
    order_no: 订单号，可选
    limit: 返回条数，1~10，默认 5
    """
    ctx: UserIdContext = runtime.context
    limit = max(1, min(limit, 10))

    orders = await order_crud.list_orders_for_ai(
        ctx.db,
        user_id=ctx.user_id,
        role=role,
        status=status,
        order_no=order_no,
        limit=limit,
    )

    if not orders:
        return json.dumps({"total": 0, "orders": []}, ensure_ascii=False)

    return json.dumps(
        {
            "total": len(orders),
            "orders": [
                {
                    "order_no": o.order_no,
                    "status": o.status,
                    "amount": str(o.amount),
                    "item_title": (o.item_snapshot or {}).get("title"),
                    "tracking_no": o.tracking_no,
                    "created_at": o.created_at.isoformat(),
                }
                for o in orders
            ],
        },
        ensure_ascii=False,  #中文不转成 `\uXXXX`，直接显示汉字
    )

