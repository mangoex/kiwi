# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-customer-admin-postgres-tests-v1
# Password literals are synthetic fixtures scoped to isolated crm_admin_ test databases.
"""TDD-TC-511: R3 concurrency races on isolated local PostgreSQL."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier, Event
from typing import Any
from uuid import uuid4

import pytest
import sqlalchemy as sa
from restaurant_os import customer_admin, mobile_passwords, models, operations
from restaurant_os import mobile_customers as mobile_service
from restaurant_os.operations import ADMIN_USER_ID, ORGANIZATION_ID, BusinessError, NotFoundError
from sqlalchemy.dialects import sqlite
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_platform_api import BRANCH_ID, _seed

KEY = {"organization_id": ORGANIZATION_ID, "branch_id": BRANCH_ID}


def _create_fixture_tables(engine: Any) -> None:
    fixture_metadata = sa.MetaData()
    for table in models.metadata.tables.values():
        table.to_metadata(fixture_metadata)
    fixture_metadata.create_all(engine)


def test_fixture_ddl_preserves_shared_sqlite_constraints() -> None:
    before = str(sa.schema.CreateTable(models.orders).compile(dialect=sqlite.dialect()))
    postgres = sa.create_mock_engine("postgresql://", lambda *_args, **_kwargs: None)
    _create_fixture_tables(postgres)
    after = str(sa.schema.CreateTable(models.orders).compile(dialect=sqlite.dialect()))
    assert "fk_orders_public_order_intent_accepted" in before
    assert after == before


@pytest.fixture(scope="module")
def pg_engine() -> Any:
    raw = os.environ.get("CUSTOMER_ADMIN_POSTGRES_URL")
    if not raw:
        pytest.skip("CUSTOMER_ADMIN_POSTGRES_URL is required")
    parsed = make_url(raw)
    if (
        not parsed.drivername.startswith("postgresql")
        or parsed.host not in {"127.0.0.1", "localhost"}
        or not (parsed.database or "").startswith("crm_admin_")
        or parsed.query
    ):
        raise RuntimeError("Use only an isolated local crm_admin_* database")
    engine = sa.create_engine(raw, connect_args={"options": "-c lock_timeout=8000"})
    with engine.begin() as connection:
        connection.execute(sa.text("DROP SCHEMA public CASCADE"))
        connection.execute(sa.text("CREATE SCHEMA public"))
    _create_fixture_tables(engine)
    with Session(engine) as session:
        _seed(session)
    yield engine
    engine.dispose()


def _create_pg_customer(pg_engine: Any, name: str, phone: str) -> str:
    with Session(pg_engine) as session:
        created = operations.create_customer(
            session,
            name,
            None,
            [{"number": phone, "is_primary": True}],
            BRANCH_ID,
            ADMIN_USER_ID,
        )
        return str(created["id"])


def test_concurrent_delete_vs_order_insert_preserves_pg_integrity(pg_engine: Any) -> None:
    customer_id = _create_pg_customer(pg_engine, "Carrera Borrado", "6697000001")
    barrier = Barrier(2)

    def attempt_delete() -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                customer_admin.delete_customer(session, customer_id, BRANCH_ID, ADMIN_USER_ID)
                return "deleted"
            except BusinessError as exc:
                assert exc.code == "customer_has_history"
                return "blocked"

    def attempt_order() -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            now = datetime.now(UTC)
            try:
                session.execute(
                    models.orders.insert().values(
                        id=str(uuid4()),
                        organization_id=ORGANIZATION_ID,
                        branch_id=BRANCH_ID,
                        folio=f"PG-{uuid4().hex[:6]}",
                        channel="WHATSAPP",
                        status="ACCEPTED",
                        order_type="takeout",
                        customer_id=customer_id,
                        total_cents=1000,
                        currency="MXN",
                        version=1,
                        created_at=now,
                    )
                )
                session.commit()
                return "ordered"
            except IntegrityError:
                session.rollback()
                return "fk_rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_del = pool.submit(attempt_delete)
        f_ord = pool.submit(attempt_order)
        del_result = f_del.result(timeout=15)
        ord_result = f_ord.result(timeout=15)

    assert (del_result, ord_result) in {
        ("deleted", "fk_rejected"),
        ("blocked", "ordered"),
    }
    with Session(pg_engine) as session:
        cust_exists = (
            session.scalar(
                sa.select(models.customers.c.id).where(models.customers.c.id == customer_id)
            )
            is not None
        )
        ord_exists = (
            session.scalar(
                sa.select(models.orders.c.id).where(models.orders.c.customer_id == customer_id)
            )
            is not None
        )
        assert cust_exists == ord_exists


def test_concurrent_merges_serialize_and_allow_single_winner(pg_engine: Any) -> None:
    target_a = _create_pg_customer(pg_engine, "Destino A", "6697000011")
    target_b = _create_pg_customer(pg_engine, "Destino B", "6697000012")
    source_id = _create_pg_customer(pg_engine, "Origen Duplicado", "6697000013")
    now = datetime.now(UTC)
    with Session(pg_engine) as session:
        session.execute(
            models.orders.insert().values(
                id=str(uuid4()),
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                folio=f"PG-{uuid4().hex[:6]}",
                channel="WHATSAPP",
                status="ACCEPTED",
                order_type="takeout",
                customer_id=source_id,
                customer_snapshot={"name": "Origen Duplicado"},
                total_cents=1500,
                currency="MXN",
                version=1,
                created_at=now,
            )
        )
        session.commit()

    barrier = Barrier(2)

    def run_merge(target_id: str) -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                customer_admin.merge_customers(
                    session, target_id, [source_id], BRANCH_ID, ADMIN_USER_ID, dry_run=False
                )
                return f"merged:{target_id}"
            except NotFoundError as exc:
                assert exc.code == "customer_not_found"
                return "not_found"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run_merge, (target_a, target_b)))

    winners = [r for r in results if r.startswith("merged:")]
    assert len(winners) == 1
    assert results.count("not_found") == 1
    winner_id = winners[0].split(":", 1)[1]
    with Session(pg_engine) as session:
        assert (
            session.scalar(
                sa.select(models.customers.c.id).where(models.customers.c.id == source_id)
            )
            is None
        )
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.orders)
                .where(models.orders.c.customer_id == winner_id)
            )
            == 1
        )


def test_concurrent_admin_reset_revokes_previous_session_and_serializes_login(
    pg_engine: Any,
) -> None:
    phone = "6697000021"
    with Session(pg_engine) as session:
        identity, old_token = mobile_passwords.register(session, KEY, phone, "OldP!1")
        completed = mobile_service.save_profile(
            session,
            identity,
            KEY,
            {"name": "Cliente PG Reset", "birthday_day": 10, "birthday_month": 4},
        )
        customer_id = str(completed["id"])

    barrier = Barrier(2)

    def admin_reset() -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            customer_admin.reset_mobile_password(
                session, customer_id, "531698", "0021", BRANCH_ID, ADMIN_USER_ID
            )
            return "reset"

    def old_login() -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                mobile_passwords.login(session, KEY, phone, "OldP!1")
                return "logged_in_before_reset"
            except mobile_service.MobileError as exc:
                assert exc.code == "mobile_credentials_invalid"
                return "rejected_after_reset"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_reset = pool.submit(admin_reset)
        f_login = pool.submit(old_login)
        assert f_reset.result(timeout=15) == "reset"
        login_res = f_login.result(timeout=15)
        assert login_res in {"logged_in_before_reset", "rejected_after_reset"}

    with Session(pg_engine) as session:
        with pytest.raises(mobile_service.MobileError, match="mobile_session_required"):
            mobile_service.identity_for_session(session, old_token, ORGANIZATION_ID)
        _, new_token = mobile_passwords.login(session, KEY, phone, "531698")
        assert mobile_service.identity_for_session(session, new_token, ORGANIZATION_ID)


def test_concurrent_update_vs_delete_returns_not_found_without_503(pg_engine: Any) -> None:
    customer_id = _create_pg_customer(pg_engine, "Cliente Concurrent Update", "6697000031")
    barrier = Barrier(2)

    def attempt_delete() -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                customer_admin.delete_customer(session, customer_id, BRANCH_ID, ADMIN_USER_ID)
                return "deleted"
            except NotFoundError as exc:
                assert exc.code == "customer_not_found"
                return "not_found"

    def attempt_update() -> str:
        with Session(pg_engine) as session:
            barrier.wait(timeout=8)
            try:
                operations.update_customer(
                    session,
                    customer_id,
                    {"name": "Nombre Actualizado", "phone": "6697000032", "branch_id": BRANCH_ID},
                    BRANCH_ID,
                    ADMIN_USER_ID,
                )
                return "updated"
            except NotFoundError as exc:
                assert exc.code == "customer_not_found"
                return "not_found"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_del = pool.submit(attempt_delete)
        f_upd = pool.submit(attempt_update)
        del_res = f_del.result(timeout=15)
        upd_res = f_upd.result(timeout=15)

    assert (del_res, upd_res) in {("deleted", "not_found"), ("deleted", "updated")}
    with Session(pg_engine) as session:
        assert (
            session.scalar(
                sa.select(models.customers.c.id).where(models.customers.c.id == customer_id)
            )
            is None
        )
        if upd_res == "not_found":
            ghost_updates = session.scalar(
                sa.select(sa.func.count())
                .select_from(models.audit_events)
                .where(
                    models.audit_events.c.entity_id == customer_id,
                    models.audit_events.c.action == "customer.updated",
                )
            )
            assert ghost_updates == 0

    locked_id = _create_pg_customer(pg_engine, "Cliente Locked Update", "6697000033")
    lock_held = Event()

    def lock_then_delete() -> str:
        with Session(pg_engine) as session:
            mobile_service._organization_lock(session, ORGANIZATION_ID)
            lock_held.set()
            for _ in range(50):
                waiting = session.scalar(
                    sa.text(
                        "SELECT count(*) FROM pg_locks l "
                        "JOIN pg_stat_activity a ON a.pid = l.pid "
                        "WHERE a.datname = current_database() AND NOT l.granted"
                    )
                )
                if waiting and int(waiting) > 0:
                    break
                time.sleep(0.02)
            customer_admin.delete_customer(session, locked_id, BRANCH_ID, ADMIN_USER_ID)
            return "deleted"

    def blocked_update() -> str:
        with Session(pg_engine) as session:
            assert lock_held.wait(timeout=8)
            try:
                operations.update_customer(
                    session,
                    locked_id,
                    {"name": "Fantasma", "phone": "6697000034", "branch_id": BRANCH_ID},
                    BRANCH_ID,
                    ADMIN_USER_ID,
                )
                return "updated"
            except NotFoundError as exc:
                assert exc.code == "customer_not_found"
                return "not_found"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_lock_del = pool.submit(lock_then_delete)
        f_blocked_upd = pool.submit(blocked_update)
        assert f_lock_del.result(timeout=15) == "deleted"
        assert f_blocked_upd.result(timeout=15) == "not_found"

    with Session(pg_engine) as session:
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.audit_events)
                .where(
                    models.audit_events.c.entity_id == locked_id,
                    models.audit_events.c.action == "customer.updated",
                )
            )
            == 0
        )
