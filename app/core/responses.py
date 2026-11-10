from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


def ok(data: Any = None, message: str = "ok", status_code: int = 200) -> JSONResponse:
    # 统一响应壳：{code, message, data}；code=0 表示成功，响应成功时调用
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder({"code": 0, "message": message, "data": data}),
    )
#`jsonable_encoder` 默认转换规则会把 Decimal 变成 float，导致 `9.90 → 9.9`。会丢失金钱的精度，所以在传的时候要转成str再传。