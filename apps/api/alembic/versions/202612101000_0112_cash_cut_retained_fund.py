"""Add retained_fund_cents to user_cash_cuts for next-shift opening suggestion.

Revision ID: 0112_cash_cut_retained_fund
Revises: 0111_branch_tz_and_primavera_hours
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0112_cash_cut_retained_fund"
down_revision: str | None = "0111_branch_tz_and_primavera_hours"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("user_cash_cuts") as batch:
        batch.add_column(sa.Column("retained_fund_cents", sa.Integer(), nullable=True))
        batch.create_check_constraint(
            "ck_user_cash_cuts_retained_fund",
            "retained_fund_cents IS NULL OR (retained_fund_cents >= 0 "
            "AND (counted_cash_cents IS NULL OR retained_fund_cents <= counted_cash_cents))",
        )


def downgrade() -> None:
    with op.batch_alter_table("user_cash_cuts") as batch:
        batch.drop_constraint("ck_user_cash_cuts_retained_fund", type_="check")
        batch.drop_column("retained_fund_cents")
