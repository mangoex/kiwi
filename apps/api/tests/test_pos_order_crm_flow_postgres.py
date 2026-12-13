# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-pos-order-crm-pg-tests-v1
# Phone numbers and credentials in this file are synthetic test fixtures scoped to tests.
"""PostgreSQL 16 concurrency, Alembic 0113, partial unique index & cross-branch CRM tests."""

from __future__ import annotations

import os
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fixture_metadata import create_fixture_tables
from restaurant_os import birthday_courtesy, models, operations
from restaurant_os.config import get_settings
from restaurant_os.operations import ORGANIZATION_ID, BusinessError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_platform_api import ADMIN_USER_ID, BRANCH_ID, _seed

BURGER_ID = "018f6f73-2d0a-74f0-8f1c-000000000111"
SECOND_BRANCH_ID = "018f6f73-2d0a-74f0-8f1c-000000000099"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
ALEMBIC_DIR = Path(__file__).resolve().parents[1] / "alembic"


def _postgres_url() -> str:
    raw_url = os.environ.get("POS_ORDER_CRM_POSTGRES_URL") or os.environ.get("TEST_DATABASE_URL")
    if not raw_url:
        pytest.skip("Set POS_ORDER_CRM_POSTGRES_URL to run PostgreSQL 0113 concurrency tests.")
    url = make_url(raw_url)
    if url.drivername != "postgresql+psycopg":
        pytest.fail("POS_ORDER_CRM_POSTGRES_URL must use postgresql+psycopg:// driver.")
    if (url.host or "") not in {"127.0.0.1", "localhost"}:
        pytest.fail("POS_ORDER_CRM_POSTGRES_URL must target localhost or 127.0.0.1.")
    if not (url.database or "").startswith("pos_crm_"):
        pytest.fail("POS_ORDER_CRM_POSTGRES_URL database name must start with 'pos_crm_'.")
    if url.query:
        pytest.fail("POS_ORDER_CRM_POSTGRES_URL must not contain query parameters.")
    return raw_url


def _alembic_config() -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_DIR))
    return cfg


def _reset_public_schema(engine: Any) -> None:
    with engine.begin() as conn:
        conn.execute(sa.text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(sa.text("CREATE SCHEMA public"))


def _seed_second_branch_and_cashier(session: Session) -> str:
    now = datetime.now(timezone.utc)
    cashier_id = f"pg-cashier-{uuid4().hex[:8]}"
    role_id = f"pg-role-{uuid4().hex[:8]}"
    branch_row = dict(
        session.execute(sa.select(models.branches).where(models.branches.c.id == BRANCH_ID))
        .mappings()
        .one()
    )
    session.execute(
        models.branches.insert().values(
            **{
                **branch_row,
                "id": SECOND_BRANCH_ID,
                "name": "Sucursal Chapultepec PG",
                "code": "CHAP-PG",
                "timezone": "America/Mazatlan",
                "city": "Culiacán",
                "state": "Sinaloa",
                "status": "active",
                "created_at": now,
                "updated_at": now,
            }
        )
    )
    session.execute(
        models.warehouses.insert().values(
            id=f"wh-pg-{uuid4().hex[:8]}",
            organization_id=ORGANIZATION_ID,
            branch_id=SECOND_BRANCH_ID,
            name="Almacén Chapultepec PG",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.users.insert().values(
            id=cashier_id,
            organization_id=ORGANIZATION_ID,
            email=f"{cashier_id}@kiwi.test",
            display_name="Cajero Sucursal B",
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    session.execute(
        models.roles.insert().values(
            id=role_id,
            organization_id=ORGANIZATION_ID,
            name=f"Role {cashier_id}",
            scope="branch",
            created_at=now,
        )
    )
    session.execute(
        models.user_roles.insert().values(
            user_id=cashier_id,
            role_id=role_id,
            branch_id=SECOND_BRANCH_ID,
        )
    )
    for perm_code in ("orders.create", "orders.read"):
        perm_id = session.scalar(
            sa.select(models.permissions.c.id).where(models.permissions.c.code == perm_code)
        )
        if perm_id is None:
            perm_id = str(uuid4())
            session.execute(
                models.permissions.insert().values(
                    id=perm_id,
                    code=perm_code,
                    description=perm_code,
                    created_at=now,
                )
            )
        session.execute(
            models.role_permissions.insert().values(role_id=role_id, permission_id=perm_id)
        )
    session.commit()
    return cashier_id


@pytest.fixture()
def pg_engine(monkeypatch: pytest.MonkeyPatch) -> Generator[Any, None, None]:
    pg_url = _postgres_url()
    monkeypatch.setenv("DATABASE_URL", pg_url)
    get_settings.cache_clear()
    engine = sa.create_engine(pg_url, pool_pre_ping=True, pool_size=6, max_overflow=4)
    _reset_public_schema(engine)
    create_fixture_tables(engine)
    with Session(engine) as session:
        _seed(session)
        operations.open_cash_shift(
            session,
            opening_cash_cents=10000,
            register_code="CAJA-01",
            branch_id=BRANCH_ID,
            actor_user_id=ADMIN_USER_ID,
        )
    try:
        yield engine
    finally:
        engine.dispose()
        get_settings.cache_clear()


def test_alembic_0113_postgres_upgrade_downgrade_and_history_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pg_url = _postgres_url()
    monkeypatch.setenv("DATABASE_URL", pg_url)
    get_settings.cache_clear()
    engine = sa.create_engine(pg_url, pool_pre_ping=True)
    try:
        _reset_public_schema(engine)
        cfg = _alembic_config()
        command.upgrade(cfg, "head")

        inspector = sa.inspect(engine)
        tables = set(inspector.get_table_names())
        assert "organization_birthday_policies" in tables
        assert "customer_birthday_redemptions" in tables

        customer_cols = {col["name"] for col in inspector.get_columns("customers")}
        expected_customer_cols = {
            "marketing_opt_in",
            "marketing_opt_in_at",
            "privacy_notice_accepted_at",
        }
        assert expected_customer_cols <= customer_cols

        order_cols = {col["name"] for col in inspector.get_columns("orders")}
        assert {
            "delivery_cash_tender_cents",
            "estimated_pickup_time",
        } <= order_cols

        with engine.connect() as conn:
            idx_def = conn.execute(
                sa.text(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE tablename = 'customer_birthday_redemptions' "
                    "AND indexname = 'uq_birthday_redemption_active_customer_year'"
                )
            ).scalar()
        assert idx_def is not None
        assert "UNIQUE INDEX" in idx_def.upper()
        assert "REDEEMED" in idx_def

        # Downgrade cleanly while customer_birthday_redemptions is empty
        command.downgrade(cfg, "0112_cash_cut_retained_fund")
        inspector_after = sa.inspect(engine)
        assert "customer_birthday_redemptions" not in set(inspector_after.get_table_names())
        assert "organization_birthday_policies" not in set(inspector_after.get_table_names())

        # Re-upgrade and insert redemption history -> downgrade must refuse
        command.upgrade(cfg, "head")
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            for table, values in (
                (
                    models.organizations,
                    {
                        "id": "pg-org-1",
                        "name": "Org PG",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.legal_entities,
                    {
                        "id": "pg-le-1",
                        "organization_id": "pg-org-1",
                        "name": "LE PG",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.business_units,
                    {
                        "id": "pg-bu-1",
                        "organization_id": "pg-org-1",
                        "legal_entity_id": "pg-le-1",
                        "name": "BU PG",
                        "code": "BUPG",
                        "unit_type": "restaurant",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.branches,
                    {
                        "id": "pg-br-1",
                        "organization_id": "pg-org-1",
                        "legal_entity_id": "pg-le-1",
                        "business_unit_id": "pg-bu-1",
                        "name": "BR PG",
                        "code": "BRPG",
                        "timezone": "America/Mazatlan",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.users,
                    {
                        "id": "pg-u-1",
                        "organization_id": "pg-org-1",
                        "email": "pg@kiwi.test",
                        "display_name": "PG User",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.customers,
                    {
                        "id": "pg-c-1",
                        "organization_id": "pg-org-1",
                        "origin_branch_id": "pg-br-1",
                        "name": "PG Customer",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.orders,
                    {
                        "id": "pg-o-1",
                        "organization_id": "pg-org-1",
                        "branch_id": "pg-br-1",
                        "customer_id": "pg-c-1",
                        "folio": "PG-F-1",
                        "channel": "POS",
                        "status": "SCHEDULED",
                        "total_cents": 1000,
                        "currency": "MXN",
                        "order_type": "takeout",
                        "created_at": now,
                    },
                ),
                (
                    models.customer_birthday_redemptions,
                    {
                        "id": "pg-r-1",
                        "organization_id": "pg-org-1",
                        "branch_id": "pg-br-1",
                        "customer_id": "pg-c-1",
                        "order_id": "pg-o-1",
                        "redemption_year": 2026,
                        "status": "REDEEMED",
                        "discount_cents": 500,
                        "policy_snapshot": {"benefit_type": "percent"},
                        "redeemed_by_user_id": "pg-u-1",
                        "redeemed_at": now,
                    },
                ),
            ):
                conn.execute(table.insert().values(**values))

        with pytest.raises(RuntimeError, match="birthday redemption history"):
            command.downgrade(cfg, "0112_cash_cut_retained_fund")
    finally:
        engine.dispose()
        get_settings.cache_clear()


def test_concurrent_phone_registration_single_winner_and_cross_branch_lookup(
    pg_engine: Any,
) -> None:
    with Session(pg_engine) as session:
        cashier_id = _seed_second_branch_and_cashier(session)

    barrier = Barrier(2)

    def attempt_register(variant_idx: int) -> tuple[str, str]:
        phone_variant = "6671234567" if variant_idx == 0 else "+52 667 123 4567"
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                created = operations.create_customer(
                    session,
                    name=f"Cliente Concurrente {variant_idx}",
                    email=None,
                    phones=[{"number": phone_variant, "is_primary": True}],
                    branch_id=BRANCH_ID,
                    actor_user_id=ADMIN_USER_ID,
                    birthday={"day": 15, "month": 6},
                    marketing_opt_in=True,
                    privacy_notice_accepted=True,
                )
                return ("created", str(created["id"]))
            except BusinessError as exc:
                session.rollback()
                assert exc.code == "customer_phone_already_exists"
                return ("duplicate", exc.code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt_register, (0, 1)))

    winners = [item for item in outcomes if item[0] == "created"]
    duplicates = [item for item in outcomes if item[0] == "duplicate"]
    assert len(winners) == 1
    assert len(duplicates) == 1
    winner_id = winners[0][1]

    with Session(pg_engine) as session:
        active_phone_rows = session.scalar(
            sa.select(sa.func.count())
            .select_from(models.customer_phones)
            .where(
                models.customer_phones.c.normalized_number == "+526671234567",
                models.customer_phones.c.status == "active",
            )
        )
        assert active_phone_rows == 1

        # Cross-branch cashier lookup on SECOND_BRANCH_ID finds customer without financial leakage
        lookup = operations.lookup_pos_customers(
            session, SECOND_BRANCH_ID, "6671234567", cashier_id
        )
        assert lookup["exact_match"] is not None
        assert lookup["exact_match"]["id"] == winner_id
        for forbidden_key in ("order_summary", "customer_segment", "total_spent_cents"):
            assert forbidden_key not in lookup["exact_match"]


def test_concurrent_birthday_courtesy_partial_index_and_cancel_reversal(
    pg_engine: Any,
) -> None:
    with Session(pg_engine) as session:
        today_local = birthday_courtesy.branch_local_today(session, BRANCH_ID)
        birthday_courtesy.upsert_birthday_policy(
            session,
            {
                "enabled": True,
                "window_mode": "day",
                "benefit_type": "percent",
                "benefit_value": "20.00",
                "benefit_description": "20% cumpleaños PG",
                "requires_supervisor": False,
            },
            ADMIN_USER_ID,
        )
        customer = operations.create_customer(
            session,
            name="Cumpleañero PG",
            email=None,
            phones=[{"number": "6679001122", "is_primary": True}],
            branch_id=BRANCH_ID,
            actor_user_id=ADMIN_USER_ID,
            birthday={"day": today_local.day, "month": today_local.month},
            marketing_opt_in=True,
            privacy_notice_accepted=True,
        )
        status_before = birthday_courtesy.evaluate_customer_birthday_status(
            session, customer["id"], BRANCH_ID
        )
        assert status_before["eligible"] is True

    customer_id = str(customer["id"])
    barrier = Barrier(2)

    def attempt_redeem(thread_idx: int) -> tuple[str, Any]:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                order = operations.create_local_order(
                    session,
                    [{"product_id": BURGER_ID, "quantity": 1}],
                    order_type="takeout",
                    branch_id=BRANCH_ID,
                    register_id="CAJA-01",
                    actor_user_id=ADMIN_USER_ID,
                    customer_id=customer_id,
                    idempotency_key=f"pg-bday-race-{thread_idx}",
                    apply_birthday_courtesy=True,
                )
                return ("redeemed", order)
            except BusinessError as exc:
                session.rollback()
                assert exc.code == "birthday_courtesy_already_redeemed"
                return ("rejected", exc.code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt_redeem, (0, 1)))

    winners = [item for item in outcomes if item[0] == "redeemed"]
    rejections = [item for item in outcomes if item[0] == "rejected"]
    assert len(winners) == 1
    assert len(rejections) == 1
    winning_order = winners[0][1]
    assert winning_order["birthday_courtesy_applied"] is True
    assert winning_order["birthday_discount_cents"] > 0

    # Raw SQL INSERT proof that partial unique index blocks duplicate active REDEEMED rows
    with Session(pg_engine) as session:
        now = datetime.now(timezone.utc)
        dummy_order_id = str(uuid4())
        cash_shift_id = session.scalar(
            sa.select(models.cash_shifts.c.id).where(models.cash_shifts.c.branch_id == BRANCH_ID)
        )
        session.execute(
            models.orders.insert().values(
                id=dummy_order_id,
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                cash_shift_id=cash_shift_id,
                customer_id=customer_id,
                folio=f"PG-RAW-{uuid4().hex[:6]}",
                channel="POS",
                status="ACCEPTED",
                order_type="takeout",
                total_cents=1000,
                currency="MXN",
                created_at=now,
            )
        )
        session.flush()
        with pytest.raises(IntegrityError):
            with session.begin_nested():
                session.execute(
                    models.customer_birthday_redemptions.insert().values(
                        id=str(uuid4()),
                        organization_id=ORGANIZATION_ID,
                        branch_id=BRANCH_ID,
                        customer_id=customer_id,
                        order_id=dummy_order_id,
                        redemption_year=today_local.year,
                        status="REDEEMED",
                        discount_cents=100,
                        policy_snapshot={"benefit_type": "percent"},
                        redeemed_by_user_id=ADMIN_USER_ID,
                        redeemed_at=now,
                    )
                )
        session.rollback()

    # Cancel winning order -> flips active redemption to REVERSED and allows new REDEEMED
    with Session(pg_engine) as session:
        operations.cancel_order(
            session,
            str(winning_order["id"]),
            reason="Cancelación en PG para probar reversión de cortesía",
            actor_user_id=ADMIN_USER_ID,
        )
        status_after = birthday_courtesy.evaluate_customer_birthday_status(
            session, customer_id, BRANCH_ID
        )
        assert status_after["eligible"] is True

        re_redeemed = operations.create_local_order(
            session,
            [{"product_id": BURGER_ID, "quantity": 1}],
            order_type="takeout",
            branch_id=BRANCH_ID,
            register_id="CAJA-01",
            actor_user_id=ADMIN_USER_ID,
            customer_id=customer_id,
            idempotency_key="pg-bday-rereedem-after-cancel",
            apply_birthday_courtesy=True,
        )
        assert re_redeemed["birthday_courtesy_applied"] is True

        rows = (
            session.execute(
                sa.select(models.customer_birthday_redemptions.c.status)
                .where(
                    models.customer_birthday_redemptions.c.customer_id == customer_id,
                    models.customer_birthday_redemptions.c.redemption_year == today_local.year,
                )
                .order_by(models.customer_birthday_redemptions.c.redeemed_at.asc())
            )
            .scalars()
            .all()
        )
        assert rows == ["REVERSED", "REDEEMED"]
