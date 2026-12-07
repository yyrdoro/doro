"""add order address snapshot

Revision ID: eb563a5f7efd
Revises: 131d2ecadb68
Create Date: 2026-12-07 19:47:08.865293

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'eb563a5f7efd'
down_revision: Union[str, Sequence[str], None] = '131d2ecadb68'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column(
            "address_snapshot", sa.JSON(), nullable=True,
            comment="下单时的收货地址快照（用户后续修改地址不影响历史订单）",
        ),
    )


def downgrade() -> None:
    op.drop_column("orders", "address_snapshot")
