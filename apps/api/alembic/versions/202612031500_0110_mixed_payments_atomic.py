"""Support atomic mixed payments with settlement_group_id and leg_index.

Revision ID: 0110_mixed_payments_atomic
Revises: 0109_purchase_general_discount
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0110_mixed_payments_atomic"
down_revision: str | None = "0109_purchase_general_discount"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if not context.is_offline_mode():
        bind = op.get_bind()
        duplicate = bind.execute(
            sa.text(
                "SELECT order_id FROM payments WHERE status = 'CONFIRMED' "
                "GROUP BY order_id HAVING COUNT(*) > 1 LIMIT 1"
            )
        ).first()
        if duplicate:
            raise RuntimeError("Duplicate confirmed payments block mixed-payment migration 0110")

    op.drop_index("uq_payments_confirmed_order", table_name="payments")

    with op.batch_alter_table("payments") as batch:
        batch.add_column(sa.Column("settlement_group_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("leg_index", sa.Integer(), nullable=False, server_default="0"))
        batch.create_check_constraint("ck_payments_leg_index_nonnegative", "leg_index >= 0")
        batch.create_check_constraint(
            "ck_payments_mixed_leg_group",
            "leg_index = 0 OR settlement_group_id IS NOT NULL",
        )

    op.execute(sa.text("UPDATE payments SET settlement_group_id = id WHERE settlement_group_id IS NULL"))

    op.create_index(
        "uq_payments_confirmed_order_primary",
        "payments",
        ["order_id"],
        unique=True,
        sqlite_where=sa.text("status = 'CONFIRMED' AND leg_index = 0"),
        postgresql_where=sa.text("status = 'CONFIRMED' AND leg_index = 0"),
    )
    op.create_index(
        "uq_payments_confirmed_order_leg",
        "payments",
        ["order_id", "leg_index"],
        unique=True,
        sqlite_where=sa.text("status = 'CONFIRMED'"),
        postgresql_where=sa.text("status = 'CONFIRMED'"),
    )
    op.create_index("ix_payments_settlement_group", "payments", ["settlement_group_id"])


def downgrade() -> None:
    if not context.is_offline_mode():
        bind = op.get_bind()
        has_mixed_cols = bind.execute(
            sa.text(
                "SELECT 1 FROM payments "
                "WHERE leg_index > 0 OR (settlement_group_id IS NOT NULL AND settlement_group_id != id) "
                "LIMIT 1"
            )
        ).first()
        has_multi_confirmed = bind.execute(
            sa.text(
                "SELECT order_id FROM payments WHERE status = 'CONFIRMED' "
                "GROUP BY order_id HAVING COUNT(*) > 1 LIMIT 1"
            )
        ).first()
        if has_mixed_cols or has_multi_confirmed:
            raise RuntimeError("0110 downgrade blocked: mixed payment history exists")

    op.drop_index("ix_payments_settlement_group", table_name="payments")
    op.drop_index("uq_payments_confirmed_order_leg", table_name="payments")
    op.drop_index("uq_payments_confirmed_order_primary", table_name="payments")

    with op.batch_alter_table("payments") as batch:
        batch.drop_constraint("ck_payments_mixed_leg_group", type_="check")
        batch.drop_constraint("ck_payments_leg_index_nonnegative", type_="check")
        batch.drop_column("leg_index")
        batch.drop_column("settlement_group_id")

    op.create_index(
        "uq_payments_confirmed_order",
        "payments",
        ["order_id"],
        unique=True,
        sqlite_where=sa.text("status = 'CONFIRMED'"),
        postgresql_where=sa.text("status = 'CONFIRMED'"),
    )
