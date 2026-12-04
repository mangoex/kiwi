# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-mixed-payments-pg-v1
"""MIXED-PAY-001 isolated PostgreSQL 16 migration, concurrency, blind cash and SAT tests."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import uuid4

import pytest
import sqlalchemy as sa
from restaurant_os import models, operations
from restaurant_os.invoicing.sat_payment_form import resolve_sat_payment_form_for_orders
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker
from test_platform_api import ADMIN_USER_ID, BRANCH_ID, _seed

ROOT = Path(__file__).resolve().parents[3]
API_DIR = ROOT / "apps" / "api"
BURGER_ID = "018f6f73-2d0a-74f0-8f1c-000000000111"


def _validated_postgres_url() -> URL:
    raw = os.environ.get("MIXED_PAY_TEST_POSTGRES_URL") or os.environ.get(
        "POS_CASHIER_TEST_POSTGRES_URL"
    )
    if not raw:
        pytest.skip("MIXED_PAY_TEST_POSTGRES_URL or POS_CASHIER_TEST_POSTGRES_URL required")
    url = make_url(raw)
    assert not url.query, "Connection query overrides are forbidden for isolated fixture"
    assert url.get_backend_name() == "postgresql"
    assert url.host in {"127.0.0.1", "localhost"}
    assert url.database != "restaurantos" and "kiwi-postgres" not in raw.lower()
    return url


def _run_alembic(url: URL, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "RESTAURANTOS_DATABASE_URL": url.render_as_string(hide_password=False),
    }
    env.pop("DATABASE_URL", None)
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


@pytest.fixture
def pg_mixed() -> Iterator[tuple[sa.Engine, sessionmaker[Session], str]]:
    url = _validated_postgres_url()
    schema = "mixed_pay_" + uuid4().hex
    control = sa.create_engine(url)
    with control.begin() as connection:
        connection.execute(sa.schema.CreateSchema(schema))
    migration_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
    engine = sa.create_engine(
        url,
        connect_args={"options": f"-csearch_path={schema} -cstatement_timeout=15000"},
    )
    try:
        up = _run_alembic(migration_url, "upgrade", "head")
        assert up.returncode == 0, up.stdout + up.stderr
        with engine.begin() as connection:
            names = sa.inspect(connection).get_table_names(schema=schema)
            quoted = ", ".join(
                connection.dialect.identifier_preparer.quote(schema)
                + "."
                + connection.dialect.identifier_preparer.quote(name)
                for name in names
                if name != "alembic_version"
            )
            connection.execute(
                sa.text("TRUNCATE TABLE " + quoted + " RESTART IDENTITY CASCADE")
            )
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with factory() as session:
            _seed(session)
            session.execute(
                models.cash_shifts.insert().values(
                    id=str(uuid4()),
                    organization_id=operations.ORGANIZATION_ID,
                    branch_id=BRANCH_ID,
                    register_code="CAJA-01",
                    cashier_user_id=ADMIN_USER_ID,
                    status="OPEN",
                    opening_cash_cents=10_000,
                    opened_at=datetime.now(UTC),
                    created_at=datetime.now(UTC),
                )
            )
            session.commit()
        yield engine, factory, migration_url.render_as_string(hide_password=False)
    finally:
        engine.dispose()
        with control.begin() as connection:
            connection.execute(sa.text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        control.dispose()


def test_postgres_migration_0110_roundtrip_and_history_guard(
    pg_mixed: tuple[sa.Engine, sessionmaker[Session], str],
) -> None:
    """TDD-TC-503 (PostgreSQL): downgrade allowed without mixed history, blocked with mixed."""
    _engine, factory, migration_url_str = pg_mixed
    migration_url = make_url(migration_url_str)

    down = _run_alembic(migration_url, "downgrade", "0109_purchase_general_discount")
    assert down.returncode == 0, down.stdout + down.stderr
    up = _run_alembic(migration_url, "upgrade", "0110_mixed_payments_atomic")
    assert up.returncode == 0, up.stdout + up.stderr

    with factory() as session:
        order = operations.create_local_order(
            session,
            [{"product_id": BURGER_ID, "quantity": 1}],
            None,
            "takeout",
            BRANCH_ID,
            "CAJA-01",
            ADMIN_USER_ID,
            payment_method_intent="cash",
            idempotency_key="pg-m0110-create-order-001",
        )
        operations.pay_order(
            session,
            order["id"],
            None,
            actor_user_id=ADMIN_USER_ID,
            register_id="CAJA-01",
            idempotency_key="pg-m0110-mixed-001",
            payments=[
                {"method": "cash", "amount_cents": 4_500},
                {"method": "debit_card", "amount_cents": 5_000},
            ],
        )

    blocked = _run_alembic(migration_url, "downgrade", "0109_purchase_general_discount")
    assert blocked.returncode != 0
    assert "0110 downgrade blocked" in (blocked.stdout + blocked.stderr)


def test_postgres_concurrent_mixed_payment_race_and_idempotent_replay(
    pg_mixed: tuple[sa.Engine, sessionmaker[Session], str],
) -> None:
    """TDD-TC-499 (PG): barrier race winner vs payment_already_confirmed & replay."""
    _engine, factory, _ = pg_mixed
    with factory() as session:
        order_race = operations.create_local_order(
            session,
            [{"product_id": BURGER_ID, "quantity": 2}],
            None,
            "takeout",
            BRANCH_ID,
            "CAJA-01",
            ADMIN_USER_ID,
            payment_method_intent="cash",
            idempotency_key="pg-race-create-001",
        )
        order_replay = operations.create_local_order(
            session,
            [{"product_id": BURGER_ID, "quantity": 2}],
            None,
            "takeout",
            BRANCH_ID,
            "CAJA-01",
            ADMIN_USER_ID,
            payment_method_intent="cash",
            idempotency_key="pg-replay-create-001",
        )

    barrier_diff = Barrier(2)
    legs = [
        {"method": "cash", "amount_cents": 9_000},
        {"method": "credit_card", "amount_cents": 10_000},
    ]

    def compete(key: str) -> tuple[str, Any]:
        barrier_diff.wait(timeout=10)
        with factory() as session:
            try:
                res = operations.pay_order(
                    session,
                    order_race["id"],
                    None,
                    actor_user_id=ADMIN_USER_ID,
                    register_id="CAJA-01",
                    idempotency_key=key,
                    payments=legs,
                    received_cash="100.00",
                )
                return ("ok", res)
            except operations.BusinessError as exc:
                return ("err", exc.code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(compete, ["pg-race-key-001", "pg-race-key-002"]))

    assert sorted(kind for kind, _ in outcomes) == ["err", "ok"]
    assert next(val for kind, val in outcomes if kind == "err") == "payment_already_confirmed"

    with factory() as session:
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.payments)
                .where(models.payments.c.order_id == order_race["id"])
            )
            == 2
        )
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.sales_operation_snapshots)
                .where(models.sales_operation_snapshots.c.order_id == order_race["id"])
            )
            == 1
        )
        assert (
            resolve_sat_payment_form_for_orders(
                session, operations.ORGANIZATION_ID, BRANCH_ID, [order_race["id"]]
            )
            == "04"
        )

    # Same-key concurrent replay returns identical responses and 2 payment rows
    barrier_same = Barrier(2)

    def replay_race(_idx: int) -> dict[str, Any]:
        barrier_same.wait(timeout=10)
        with factory() as session:
            return operations.pay_order(
                session,
                order_replay["id"],
                None,
                actor_user_id=ADMIN_USER_ID,
                register_id="CAJA-01",
                idempotency_key="pg-same-key-replay-001",
                payments=legs,
                received_cash="100.00",
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = list(pool.map(replay_race, [1, 2]))
    assert r1 == r2
    with factory() as session:
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.payments)
                .where(models.payments.c.order_id == order_replay["id"])
            )
            == 2
        )
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.sales_operation_snapshots)
                .where(models.sales_operation_snapshots.c.order_id == order_replay["id"])
            )
            == 1
        )

    # Cross-register concurrent idempotency collision hits uq_payment_command_org_key cleanly
    with factory() as session:
        session.execute(
            models.cash_shifts.insert().values(
                id=str(uuid4()),
                organization_id=operations.ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                register_code="CAJA-02",
                cashier_user_id=ADMIN_USER_ID,
                status="OPEN",
                opening_cash_cents=10_000,
                opened_at=datetime.now(UTC),
                created_at=datetime.now(UTC),
            )
        )
        cross_1 = operations.create_local_order(
            session,
            [{"product_id": BURGER_ID, "quantity": 1}],
            None,
            "takeout",
            BRANCH_ID,
            "CAJA-01",
            ADMIN_USER_ID,
            payment_method_intent="cash",
            idempotency_key="pg-cross-create-001",
        )
        cross_2 = operations.create_local_order(
            session,
            [{"product_id": BURGER_ID, "quantity": 1}],
            None,
            "takeout",
            BRANCH_ID,
            "CAJA-02",
            ADMIN_USER_ID,
            payment_method_intent="cash",
            idempotency_key="pg-cross-create-002",
        )

    barrier_cross = Barrier(2)

    def cross_race(item: tuple[str, str]) -> tuple[str, Any]:
        oid, reg = item
        barrier_cross.wait(timeout=10)
        with factory() as session:
            try:
                res = operations.pay_order(
                    session,
                    oid,
                    None,
                    actor_user_id=ADMIN_USER_ID,
                    register_id=reg,
                    idempotency_key="pg-cross-shared-key-001",
                    payments=[
                        {"method": "cash", "amount_cents": 4_500},
                        {"method": "debit_card", "amount_cents": 5_000},
                    ],
                )
                return ("ok", res)
            except operations.BusinessError as exc:
                return ("err", exc.code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        cross_outcomes = list(
            pool.map(cross_race, [(cross_1["id"], "CAJA-01"), (cross_2["id"], "CAJA-02")])
        )
    assert sorted(kind for kind, _ in cross_outcomes) == ["err", "ok"]
    assert next(val for kind, val in cross_outcomes if kind == "err") == (
        "payment_idempotency_conflict"
    )
