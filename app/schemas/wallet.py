from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


#充值模型
class RechargeRequest(BaseModel):
    amount: Decimal = Field(
        gt=0, le=Decimal(50000), max_digits=12, decimal_places=2,
        description="充值金额，0.01 ~ 50000，最多两位小数",
    )


# 钱包流水输出模型（查询接口用）
class WalletTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="流水 ID")
    type: str = Field(description="流水类型：recharge/payment/income/refund/withdraw")
    amount: str = Field(description="变动金额，收入为正、支出为负")
    balance_after: str = Field(description="变动后余额")
    biz_type: str | None = Field(default=None, description="业务类型，如 order")
    biz_id: int | None = Field(default=None, description="关联业务 ID，如订单 ID")
    remark: str | None = Field(default=None, description="备注")
    created_at: datetime = Field(description="创建时间")