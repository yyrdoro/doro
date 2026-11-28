"""金额转换：全项目唯一的"Decimal -> 字符串"出口。

为什么需要这个文件：
- 数据库是 DECIMAL(12,2)，应用层是 Decimal，但 JSON 没有 decimal 类型；
- 直接把 Decimal 交给 jsonable_encoder 会变成 float（9.90 -> 9.9），格式和精度都丢了；
- 40 多个接口里每处手写 str() 迟早会漏，所以统一走这里。

为什么用 ROUND_HALF_UP：
Python 内置 round() 是"银行家舍入"（round(2.5) == 2），
财务口径通常要求四舍五入（2.5 -> 3），所以显式指定舍入模式。
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def money(value: Decimal | int | float | str | None) -> str | None:
    """金额转两位小数字符串；None 原样返回。

    >>> money(Decimal("9.9"))
    '9.90'
    >>> money(2.5)
    '2.50'
    >>> money("0.1")
    '0.10'
    >>> money(None) is None
    True
    """
    if value is None:
        return None
    try:
        # 先用 str() 再 Decimal：避免 float 的二进制误差（0.1 + 0.2 != 0.3）
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"金额格式不合法: {value!r}") from exc
    return str(amount.quantize(CENT, rounding=ROUND_HALF_UP))


def money_float(value: Decimal | int | float | str | None) -> float | None:
    """给确实需要数字的场景（图表、排序）用；优先用 money()。"""
    text = money(value)
    return None if text is None else float(text)
