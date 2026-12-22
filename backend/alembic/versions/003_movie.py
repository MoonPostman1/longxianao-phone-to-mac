"""Keep all meeting records. Only a confirmed film may have playback evidence."""

from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"


def upgrade():
    op.add_column("tasks", sa.Column("video_title", sa.String(100)))
    op.add_column("tasks", sa.Column("progress_ms", sa.Integer))


def downgrade():
    raise RuntimeError("保留播放记录，请通过升级前的备份恢复。")
