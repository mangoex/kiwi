"""Add general_discount_percent to purchase_documents.

Revision ID: 0109_purchase_general_discount
Revises: 0108_corporate_admin_workspace_grant
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0109_purchase_general_discount"
down_revision: str | None = "0108_corporate_admin_workspace_grant"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("purchase_documents") as batch:
        batch.add_column(
            sa.Column(
                "general_discount_percent",
                sa.Numeric(9, 6),
                nullable=False,
                server_default="0",
            )
        )
        batch.create_check_constraint(
            "ck_purchase_documents_general_discount_percent",
            "general_discount_percent >= 0 AND general_discount_percent <= 100",
        )


def downgrade() -> None:
    bind = op.get_bind()
    has_history = bind.execute(
        sa.text(
            "SELECT 1 FROM purchase_documents "
            "WHERE general_discount_percent > 0 LIMIT 1"
        )
    ).first()
    if has_history:
        raise RuntimeError(
            "0109 downgrade blocked: purchases with general_discount_percent > 0 exist"
        )
    with op.batch_alter_table("purchase_documents") as batch:
        batch.drop_constraint(
            "ck_purchase_documents_general_discount_percent", type_="check"
        )
        batch.drop_column("general_discount_percent")
