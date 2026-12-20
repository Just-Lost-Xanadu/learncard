"""个人 DeepSeek 密钥与生成任务的配置版本。"""
from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"


def upgrade():
    op.add_column("app_user", sa.Column("deepseek_key", sa.Text()))
    op.add_column("document", sa.Column("key_version", sa.String(64)))


def downgrade():
    op.drop_column("document", "key_version")
    op.drop_column("app_user", "deepseek_key")
