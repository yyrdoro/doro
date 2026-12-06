"""add address default owner

Revision ID: 131d2ecadb68
Revises: 37b2a7fc79d0
Create Date: 2026-12-06 19:53:23.111366

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '131d2ecadb68'
down_revision: Union[str, Sequence[str], None] = '37b2a7fc79d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_address",
        sa.Column(
            "default_owner",
            sa.BigInteger(),
            # 注意：必须是 VIRTUAL。STORED 会重建表，MySQL 对带外键的表
            # 重建时报 1215 Cannot add foreign key constraint。
            # VIRTUAL 不重建表，且 InnoDB 支持在虚拟列上建唯一索引。
            sa.Computed("IF(is_default, user_id, NULL)", persisted=False),
            nullable=True,
            comment="生成列：仅默认地址有值，配合唯一索引保证每人一个默认",
        ),
    )
    op.create_index("uq_user_address_default", "user_address", ["default_owner"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_user_address_default", table_name="user_address")
    op.drop_column("user_address", "default_owner")
