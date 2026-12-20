"""临时访客到期时间，已有账号保持为空。"""
from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"


def upgrade():
    op.add_column("app_user", sa.Column("guest_expires_at", sa.DateTime(timezone=True)))
    op.create_index("ix_app_user_guest_expires_at", "app_user", ["guest_expires_at"])


def downgrade():
    op.drop_index("ix_app_user_guest_expires_at", table_name="app_user")
    op.drop_column("app_user", "guest_expires_at")
