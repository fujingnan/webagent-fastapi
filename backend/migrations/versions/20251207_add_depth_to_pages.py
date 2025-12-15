"""add depth column to pages

Revision ID: 20251207_add_depth
Revises: 20251128_160000
Create Date: 2025-12-07 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20251207_add_depth"
down_revision = "20251128_160000"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add depth column to pages if it does not exist."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("pages")}

    if "depth" not in columns:
        op.add_column(
            "pages",
            sa.Column("depth", sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    """Drop depth column from pages if present."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("pages")}

    if "depth" in columns:
        op.drop_column("pages", "depth")
