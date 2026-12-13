"""POS-ORDER-CRM-001: consent columns, delivery tender/pickup, birthday policies & redemptions.

Revision ID: 0113_pos_order_crm_flow
Revises: 0112_cash_cut_retained_fund
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0113_pos_order_crm_flow"
down_revision: str | None = "0112_cash_cut_retained_fund"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column("marketing_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "customers",
        sa.Column("marketing_opt_in_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "customers",
        sa.Column("privacy_notice_accepted_at", sa.DateTime(timezone=True), nullable=True),
    )

    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("delivery_cash_tender_cents", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("estimated_pickup_time", sa.String(5), nullable=True))
        batch.create_check_constraint(
            "ck_orders_delivery_cash_tender_non_negative",
            "delivery_cash_tender_cents IS NULL OR delivery_cash_tender_cents >= 0",
        )
        batch.create_check_constraint(
            "ck_orders_estimated_pickup_time_len",
            "estimated_pickup_time IS NULL OR length(estimated_pickup_time) = 5",
        )

    op.create_table(
        "organization_birthday_policies",
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id"),
            primary_key=True,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("window_mode", sa.String(16), nullable=False, server_default="month"),
        sa.Column("benefit_type", sa.String(16), nullable=False, server_default="percent"),
        sa.Column("benefit_value", sa.Numeric(12, 2), nullable=False, server_default="100.00"),
        sa.Column("benefit_product_id", sa.String(36), sa.ForeignKey("products.id"), nullable=True),
        sa.Column(
            "benefit_description",
            sa.String(200),
            nullable=False,
            server_default="Cortesía de cumpleaños",
        ),
        sa.Column("requires_supervisor", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "window_mode IN ('day', 'week', 'month')",
            name="ck_org_birthday_policies_window_mode",
        ),
        sa.CheckConstraint(
            "benefit_type IN ('percent', 'fixed', 'courtesy', 'product')",
            name="ck_org_birthday_policies_benefit_type",
        ),
        sa.CheckConstraint(
            "benefit_value >= 0",
            name="ck_org_birthday_policies_benefit_value",
        ),
    )

    op.create_table(
        "customer_birthday_redemptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(36),
            sa.ForeignKey("organizations.id"),
            nullable=False,
        ),
        sa.Column("branch_id", sa.String(36), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("customer_id", sa.String(36), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column(
            "order_id", sa.String(36), sa.ForeignKey("orders.id"), nullable=False, unique=True
        ),
        sa.Column("redemption_year", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="REDEEMED"),
        sa.Column("discount_cents", sa.Integer(), nullable=False),
        sa.Column("policy_snapshot", sa.JSON(), nullable=False),
        sa.Column("redeemed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversed_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reversal_reason", sa.String(240), nullable=True),
        sa.CheckConstraint(
            "redemption_year >= 2020 AND redemption_year <= 2100",
            name="ck_birthday_redemptions_year_range",
        ),
        sa.CheckConstraint(
            "status IN ('REDEEMED', 'REVERSED')",
            name="ck_birthday_redemptions_status",
        ),
        sa.CheckConstraint(
            "discount_cents >= 0",
            name="ck_birthday_redemptions_discount_non_negative",
        ),
    )

    op.create_index(
        "uq_birthday_redemption_active_customer_year",
        "customer_birthday_redemptions",
        ["organization_id", "customer_id", "redemption_year"],
        unique=True,
        sqlite_where=sa.text("status = 'REDEEMED'"),
        postgresql_where=sa.text("status = 'REDEEMED'"),
    )
    op.create_index(
        "ix_birthday_redemptions_customer_year",
        "customer_birthday_redemptions",
        ["customer_id", "redemption_year"],
    )


def downgrade() -> None:
    if not context.is_offline_mode():
        bind = op.get_bind()
        redemptions_count = bind.scalar(
            sa.text("SELECT COUNT(*) FROM customer_birthday_redemptions")
        )
        if redemptions_count:
            raise RuntimeError(
                "Cannot downgrade 0113 while birthday redemption history exists"
            )

    op.drop_index("ix_birthday_redemptions_customer_year", table_name="customer_birthday_redemptions")
    op.drop_index(
        "uq_birthday_redemption_active_customer_year",
        table_name="customer_birthday_redemptions",
    )
    op.drop_table("customer_birthday_redemptions")
    op.drop_table("organization_birthday_policies")

    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("ck_orders_estimated_pickup_time_len", type_="check")
        batch.drop_constraint("ck_orders_delivery_cash_tender_non_negative", type_="check")
        batch.drop_column("estimated_pickup_time")
        batch.drop_column("delivery_cash_tender_cents")

    op.drop_column("customers", "privacy_notice_accepted_at")
    op.drop_column("customers", "marketing_opt_in_at")
    op.drop_column("customers", "marketing_opt_in")
