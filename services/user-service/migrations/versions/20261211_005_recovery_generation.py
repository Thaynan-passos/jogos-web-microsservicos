"""add recovery generation to invalidate old password recovery tokens

Revision ID: 20261211_005
Revises: 20261123_004
Create Date: 2026-12-11

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261211_005"
down_revision: str | Sequence[str] | None = "20261123_004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "recovery_generation",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.alter_column("users", "recovery_generation", server_default=None)


def downgrade() -> None:
    op.drop_column("users", "recovery_generation")
