"""Meeting tasks, session revocation and rate limiting."""

import sqlalchemy as sa
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.create_table(
        "sessions",
        sa.Column("digest", sa.String, primary_key=True),
        sa.Column("owner_id", sa.String, nullable=False),
        sa.Column("expires", sa.Integer, nullable=False),
    )
    op.create_table(
        "attempts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("at", sa.Integer, nullable=False),
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("owner_id", sa.String, nullable=False),
        sa.Column("phase", sa.String, nullable=False),
        sa.Column("summary", sa.String, nullable=False),
        sa.Column("payload", sa.LargeBinary),
        sa.Column("reason", sa.String, nullable=False),
        sa.Column("recognition", sa.String, nullable=False),
        sa.Column("created", sa.Integer, nullable=False),
        sa.Column("confirmed", sa.Integer),
        sa.Column("ended", sa.Integer),
    )
    op.create_index(
        "one_live", "tasks", ["owner_id"], unique=True, sqlite_where=sa.text("ended IS NULL")
    )
    op.create_index("by_end", "tasks", ["ended"])
