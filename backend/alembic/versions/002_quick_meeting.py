"""Keep existing join records and bind a short-lived result to its confirmation session."""

import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.add_column(
        "tasks", sa.Column("kind", sa.String, nullable=False, server_default="join")
    )
    op.add_column("tasks", sa.Column("recipient", sa.String))
    op.add_column("tasks", sa.Column("delivery", sa.LargeBinary))
    op.add_column("tasks", sa.Column("valid_until", sa.Integer))


def downgrade():
    raise RuntimeError("保留建会任务，请通过升级前的本机备份恢复。")
