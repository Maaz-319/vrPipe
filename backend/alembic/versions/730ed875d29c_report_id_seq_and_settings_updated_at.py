"""report id sequence and settings updated_at

Revision ID: 730ed875d29c
Revises: b6b09ead58b3
Create Date: 2026-12-09 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "730ed875d29c"
down_revision: str | Sequence[str] | None = "b6b09ead58b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(sa.schema.CreateSequence(sa.Sequence("report_id_seq")))
    op.add_column(
        "app_settings",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("app_settings", "updated_at")
    op.execute(sa.schema.DropSequence(sa.Sequence("report_id_seq")))
