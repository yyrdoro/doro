"""add order tracking_no

Revision ID: 9fe8a24bdfef
Revises: eb563a5f7efd
Create Date: 2026-12-24 21:01:37.697010

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9fe8a24bdfef'
down_revision: Union[str, Sequence[str], None] = 'eb563a5f7efd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("tracking_no", sa.String(64), nullable=True, comment="物流单号"),
    )


def downgrade() -> None:
    op.drop_column("orders", "tracking_no")
