"""Keep why an operation was not sent on the operation itself.

An operation cancelled before dispatch kept only its category (`precondition_failed`,
`source_changed`, ...). The reasons (an expired approval, a correction, a receipt the purchasing
system holds that OpsBridge has not read) went to the audit log alone, so the API and the
Receiving tab could not say why nothing was sent. `refusal_reasons` is that list, as the write
boundary found it. Operations refused before this upgrade have none; their reasons stay in the
audit log. Additive and nullable: the upgrade rewrites no row, and the downgrade only drops the
column.

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-29
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("operations", sa.Column("refusal_reasons", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("operations", "refusal_reasons")
