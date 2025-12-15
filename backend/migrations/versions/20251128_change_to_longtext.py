"""change text fields to longtext for maximum capacity

Revision ID: 20251128_160000
Revises: 
Create Date: 2025-11-28 16:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import LONGTEXT

# revision identifiers, used by Alembic.
revision = '20251128_160000'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 修改html字段为LONGTEXT (支持约4GB)
    op.alter_column('pages', 'html',
                   existing_type=sa.Text(),
                   type_=LONGTEXT(),
                   existing_nullable=True)
    
    # 修改raw_text字段为LONGTEXT (支持约4GB)
    op.alter_column('pages', 'raw_text',
                   existing_type=sa.Text(),
                   type_=LONGTEXT(),
                   existing_nullable=True)


def downgrade() -> None:
    # 回滚到TEXT类型
    op.alter_column('pages', 'html',
                   existing_type=LONGTEXT(),
                   type_=sa.Text(),
                   existing_nullable=True)
    
    op.alter_column('pages', 'raw_text',
                   existing_type=LONGTEXT(),
                   type_=sa.Text(),
                   existing_nullable=True)