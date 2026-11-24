from decimal import Decimal

from pydantic import BaseModel, Field


#充值模型
class RechargeRequest(BaseModel):
    amount: Decimal = Field(
        gt=0, le=Decimal("50000"), max_digits=12, decimal_places=2,
        description="充值金额，0.01 ~ 50000，最多两位小数",
    )