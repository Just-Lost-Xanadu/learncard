"""资料处理批次与卡片收藏。"""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"


def upgrade():
    op.add_column("document", sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("document", sa.Column("preview", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("document", sa.Column("card_limit", sa.Integer()))
    op.add_column("card", sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("card", sa.Column("favorite", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("card", "paused")
    op.drop_column("card", "favorite")
    for name in ("card_limit", "preview", "attempt"):
        op.drop_column("document", name)
