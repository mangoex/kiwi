# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-mixed-payments-v1
"""MIXED-PAY-001 SQLite, domain, reporting, SAT FormaPago, migration and offline tests."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

import jsonschema
import pytest
import sqlalchemy as sa
from corte_ciego_fixtures import (
    BRANCH_A,
    CASHIER_ID,
    NOW,
    ORG_ID,
    OWNER_ID,
    CashWorld,
    cash_world,
    grant_permission,
    ident,
)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from edge_gateway.runtime import create_gateway_runtime
from fastapi.testclient import TestClient
from fiscal_test_support import configure_issuer, encryption_environment
from restaurant_os import models, offline_orders
from restaurant_os import operations as ops
from restaurant_os.delivery_fee_report import report as delivery_fee_report
from restaurant_os.invoicing import commands as fiscal_commands
from restaurant_os.invoicing.eligibility import payment_snapshot
from restaurant_os.invoicing.sat_payment_form import (
    map_method_to_sat_code,
    resolve_sat_payment_form_for_orders,
    select_sat_payment_form,
)
from restaurant_os.invoicing.service import InvoicingService
from restaurant_os.offline_order_catalog import build_catalog_snapshot, build_operational_seed
from restaurant_os.offline_orders import sign_bundle
from restaurant_os.print_device_views import project_payload
from restaurant_os.reconciliation_reports import get_branch_daily_reconciliation
from sqlalchemy.orm import Session
from test_agent_expense_cash_dashboard import _client as _agent_client
from test_agent_expense_cash_dashboard import _factory as _agent_factory
from test_agent_expense_cash_dashboard import _headers as _agent_headers
from test_cash_ledger import SHIFT_ID
from test_combo_compositions import ACTOR, COMBO
from test_delivery_fee_commands import setup_delivery
from test_gateway_order_runtime import _Client as _GatewayHttpClient
from test_gateway_order_runtime import _order_grant, _runtime_config
from test_offline_order_catalog import _bundle_source
from test_order_corrections import _approved_production_request, _production_fixture
from test_order_reopen_workflow import _actors
from test_platform_api import (
    ADMIN_USER_ID,
    BRANCH_ID,
    _admin_headers,
    _client_with_seeded_database,
    _open_shift,
    _test_session_factory,
)

__all__ = ["cash_world"]

ROOT = Path(__file__).resolve().parents[3]
BURGER_ID = "018f6f73-2d0a-74f0-8f1c-000000000111"


def _grant_user_permission(session: Session, user_id: str, code: str) -> None:
    perm_id = session.scalar(
        sa.select(models.permissions.c.id).where(models.permissions.c.code == code)
    )
    if perm_id is None:
        perm_id = str(uuid4())
        session.execute(
            models.permissions.insert().values(
                id=perm_id, code=code, description=code, created_at=NOW
            )
        )
    role_id = session.scalar(
        sa.select(models.user_roles.c.role_id).where(models.user_roles.c.user_id == user_id)
    )
    assert role_id is not None
    existing = session.scalar(
        sa.select(models.role_permissions.c.role_id).where(
            models.role_permissions.c.role_id == role_id,
            models.role_permissions.c.permission_id == perm_id,
        )
    )
    if existing is None:
        session.execute(
            models.role_permissions.insert().values(role_id=role_id, permission_id=perm_id)
        )


def _seed_cashworld_product(
    session: Session,
    *,
    suffix: str,
    name: str,
    sku: str,
    station: str,
    price_cents: int,
) -> str:
    cat_id = ident(f"cat-{suffix}")
    prod_id = ident(f"prod-{suffix}")
    unit_id = ident(f"unit-{suffix}")
    item_id = ident(f"item-{suffix}")
    recipe_id = ident(f"recipe-{suffix}")
    if (
        session.scalar(
            sa.select(models.warehouses.c.id).where(models.warehouses.c.branch_id == BRANCH_A)
        )
        is None
    ):
        session.execute(
            models.warehouses.insert().values(
                id=ident(f"wh-{suffix}"),
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                name="Almacen Mixed",
                status="active",
                created_at=NOW,
                updated_at=NOW,
            )
        )
    session.execute(
        models.inventory_units.insert().values(
            id=unit_id,
            organization_id=ORG_ID,
            code=f"pz{suffix[:4]}",
            name=f"Pieza {suffix}",
            precision_scale=0,
            created_at=NOW,
        )
    )
    session.execute(
        models.inventory_items.insert().values(
            id=item_id,
            organization_id=ORG_ID,
            name=f"Insumo {suffix}",
            sku=f"INS-{sku}",
            base_unit_id=unit_id,
            item_type="ingredient",
            status="active",
            created_at=NOW,
            updated_at=NOW,
        )
    )
    session.execute(
        models.product_categories.insert().values(
            id=cat_id,
            organization_id=ORG_ID,
            name=f"Cat {suffix}",
            display_order=1,
            status="active",
            created_at=NOW,
            updated_at=NOW,
        )
    )
    session.execute(
        models.products.insert().values(
            id=prod_id,
            organization_id=ORG_ID,
            category_id=cat_id,
            name=name,
            sku=sku,
            station=station,
            status="active",
            created_at=NOW,
            updated_at=NOW,
        )
    )
    session.execute(
        models.price_versions.insert().values(
            id=ident(f"price-{suffix}"),
            organization_id=ORG_ID,
            product_id=prod_id,
            price_cents=price_cents,
            currency="MXN",
            valid_from=NOW,
            created_at=NOW,
        )
    )
    session.execute(
        models.recipes.insert().values(
            id=recipe_id,
            organization_id=ORG_ID,
            product_id=prod_id,
            output_item_id=None,
            branch_id=None,
            recipe_type="sale",
            version=1,
            status="active",
            yield_quantity=1,
            yield_unit_id=unit_id,
            valid_from=NOW,
            valid_to=None,
            created_at=NOW,
            updated_at=NOW,
        )
    )
    session.execute(
        models.recipe_components.insert().values(
            recipe_id=recipe_id,
            item_id=item_id,
            quantity_base_units=1,
            unit_id=unit_id,
            net_quantity=1,
            waste_rate=0,
            gross_quantity=1,
            sort_order=0,
            notes=None,
        )
    )
    return prod_id


def _create_order(
    client: TestClient, *, qty: int = 1, order_type: str = "takeout"
) -> dict[str, Any]:
    shift_resp = _open_shift(client, 10_000)
    if shift_resp.status_code != 200:
        assert shift_resp.status_code == 409, shift_resp.text
        assert "shift" in shift_resp.json()["detail"]["code"], shift_resp.text
    response = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": order_type,
            "payment_method_intent": "cash",
            "lines": [{"product_id": BURGER_ID, "quantity": qty}],
        },
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_atomic_mixed_payment_two_and_n_methods_single_snapshot_and_rejections() -> None:
    """TDD-TC-497: atomic 2-leg & 3-leg mixed payments, single snapshot, rejections, rollback."""
    client = _client_with_seeded_database()
    order_two = _create_order(client, qty=2)  # 19000 cents
    assert order_two["total_cents"] == 19_000

    res_two = client.post(
        f"/api/v1/orders/{order_two['id']}/payments",
        headers={**_admin_headers(), "Idempotency-Key": "mixed-pay-two-legs-001"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "cash", "amount_cents": 9_000},
                {"method": "debit_card", "amount_cents": 10_000},
            ],
            "received_cash": "100.00",
        },
    )
    assert res_two.status_code == 200, res_two.text
    body_two = res_two.json()
    assert body_two["is_mixed"] is True
    assert body_two["method"] == "mixed"
    assert body_two["amount_cents"] == 19_000
    assert body_two["cash_tender"] == {
        "received_cents": 10_000,
        "change_cents": 1_000,
        "shortfall_cents": 0,
        "can_confirm": True,
    }
    assert len(body_two["payments"]) == 2
    assert [leg["leg_index"] for leg in body_two["payments"]] == [0, 1]
    group_id = body_two["settlement_group_id"]
    assert all(leg["settlement_group_id"] == group_id for leg in body_two["payments"])

    factory = _test_session_factory(client)
    with factory() as session:
        rows = list(
            session.execute(
                sa.select(models.payments)
                .where(models.payments.c.order_id == order_two["id"])
                .order_by(models.payments.c.leg_index)
            ).mappings()
        )
        assert len(rows) == 2
        assert [row["method"] for row in rows] == ["cash", "debit_card"]
        assert [row["amount_cents"] for row in rows] == [9_000, 10_000]
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.sales_operation_snapshots)
                .where(models.sales_operation_snapshots.c.order_id == order_two["id"])
            )
            == 1
        )
        snap = (
            session.execute(
                sa.select(models.sales_operation_snapshots).where(
                    models.sales_operation_snapshots.c.order_id == order_two["id"]
                )
            )
            .mappings()
            .one()
        )
        assert snap["net_cents"] == 19_000
        assert snap["payment_id"] == rows[0]["id"]

    # 3-leg split including repeated credit_card method
    order_three = _create_order(client, qty=5)  # 47500 cents
    res_three = client.post(
        f"/api/v1/orders/{order_three['id']}/payments",
        headers={**_admin_headers(), "Idempotency-Key": "mixed-pay-three-legs-001"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "credit_card", "amount_cents": 15_000},
                {"method": "credit_card", "amount_cents": 12_500},
                {"method": "cash", "amount_cents": 20_000},
            ],
            "received_cash": "200.00",
        },
    )
    assert res_three.status_code == 200, res_three.text
    assert len(res_three.json()["payments"]) == 3

    # Delivery order mixed payment produces exactly ONE delivery_sale_snapshot and 0 missing
    deliv_client, deliv_payload, _ = setup_delivery()
    quoted = deliv_client.post(
        "/api/v1/orders/quote", headers=_admin_headers(), json=deliv_payload
    ).json()
    deliv_payload["delivery_quote_reference"] = quoted["delivery_quote_reference"]
    deliv_order = deliv_client.post(
        "/api/v1/orders", headers=_admin_headers(), json=deliv_payload
    ).json()
    deliv_paid = deliv_client.post(
        f"/api/v1/orders/{deliv_order['id']}/payments",
        headers={**_admin_headers(), "Idempotency-Key": "mixed-deliv-pay-001"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "cash", "amount_cents": 2_300},
                {"method": "transfer", "amount_cents": 10_000},
            ],
        },
    )
    assert deliv_paid.status_code == 200, deliv_paid.text
    with _test_session_factory(deliv_client)() as session:
        _grant_user_permission(session, ADMIN_USER_ID, "reports.sales.read")
        session.commit()
        assert (
            session.scalar(
                sa.select(sa.func.count())
                .select_from(models.delivery_sale_snapshots)
                .where(models.delivery_sale_snapshots.c.order_id == deliv_order["id"])
            )
            == 1
        )
        now = datetime.now(UTC)
        rep = delivery_fee_report(
            session,
            ADMIN_USER_ID,
            BRANCH_ID,
            now - timedelta(hours=1),
            now + timedelta(hours=1),
        )
        assert rep["legacy_not_captured"] == 0
        assert rep["summary"]["entry_count"] == 1

    # Invalid splits & ambiguous mixed payloads fail closed
    bad_order = _create_order(client, qty=1)
    quote_null = client.post(
        "/api/v1/orders/quote",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "lines": [], "payments": None},
    )
    assert quote_null.status_code == 409
    assert quote_null.json()["detail"]["code"] == "invalid_payment_split"

    preview_null = client.post(
        f"/api/v1/orders/{bad_order['id']}/payment-preview",
        headers=_admin_headers(),
        json={"payments": None},
    )
    assert preview_null.status_code == 409
    assert preview_null.json()["detail"]["code"] == "invalid_payment_split"

    bad_cases: list[tuple[dict[str, Any], str]] = [
        ({"register_id": "CAJA-01", "payments": None}, "invalid_payment_split"),
        ({"register_id": "CAJA-01", "payments": []}, "invalid_payment_split"),
        (
            {
                "register_id": "CAJA-01",
                "payments": [{"method": "cash", "amount_cents": 100} for _ in range(11)],
            },
            "invalid_payment_split",
        ),
        (
            {
                "register_id": "CAJA-01",
                "method": "cash",
                "amount_cents": 9_500,
                "payments": [{"method": "cash", "amount_cents": 9_500}],
            },
            "invalid_payment_split",
        ),
        (
            {
                "register_id": "CAJA-01",
                "payments": [{"method": "cash", "amount_cents": 9_500, "extra": 1}],
            },
            "invalid_payment_split",
        ),
        (
            {
                "register_id": "CAJA-01",
                "payments": [{"method": "cash", "amount_cents": 0}],
            },
            "invalid_payment_amount",
        ),
        (
            {
                "register_id": "CAJA-01",
                "payments": [{"method": "cash", "amount_cents": True}],
            },
            "invalid_payment_amount",
        ),
        (
            {
                "register_id": "CAJA-01",
                "payments": [{"method": "cash", "amount_cents": 9500.5}],
            },
            "invalid_payment_amount",
        ),
        (
            {
                "register_id": "CAJA-01",
                "payments": [{"method": "crypto", "amount_cents": 9_500}],
            },
            "invalid_payment_method",
        ),
        (
            {
                "register_id": "CAJA-01",
                "payments": [
                    {"method": "cash", "amount_cents": 4_000},
                    {"method": "debit_card", "amount_cents": 5_000},
                ],
            },
            "payment_total_mismatch",
        ),
    ]
    for idx, (payload, expected_code) in enumerate(bad_cases):
        resp = client.post(
            f"/api/v1/orders/{bad_order['id']}/payments",
            headers={**_admin_headers(), "Idempotency-Key": f"mixed-bad-case-{idx:03d}"},
            json=payload,
        )
        assert resp.status_code == 409, f"case {idx}: {resp.text}"
        assert resp.json()["detail"]["code"] == expected_code

    # Failure hook after leg insertion and after sales snapshot leaves 0 persisted legs
    for stage in ("after_payment_leg_insert", "after_sales_snapshot"):
        with factory() as session:
            with pytest.raises(RuntimeError, match=stage):
                ops.pay_order(
                    session,
                    bad_order["id"],
                    None,
                    actor_user_id=ADMIN_USER_ID,
                    register_id="CAJA-01",
                    idempotency_key=f"hook-fail-{stage}",
                    payments=[
                        {"method": "cash", "amount_cents": 4_500},
                        {"method": "debit_card", "amount_cents": 5_000},
                    ],
                    _failure_hook=lambda step, target=stage: (
                        (_ for _ in ()).throw(RuntimeError(target)) if step == target else None
                    ),
                )
        with factory() as session:
            assert (
                session.scalar(
                    sa.select(sa.func.count())
                    .select_from(models.payments)
                    .where(models.payments.c.order_id == bad_order["id"])
                )
                == 0
            )


def test_mixed_payment_cash_tender_uses_cash_legs_only() -> None:
    """TDD-TC-498: quote, preview and pay validate received_cash solely against cash legs."""
    client = _client_with_seeded_database()
    order = _create_order(client, qty=5)  # 47500; e.g. 27500 debit + 20000 cash
    path = f"/api/v1/orders/{order['id']}"

    # Quote endpoint supports split preview + cash tender against cash portion
    quote_res = client.post(
        "/api/v1/orders/quote",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "lines": [{"product_id": BURGER_ID, "quantity": 5}],
            "payments": [
                {"method": "debit_card", "amount_cents": 27_500},
                {"method": "cash", "amount_cents": 10_000},
                {"method": "cash", "amount_cents": 10_000},
            ],
            "received_cash": "500.00",
        },
    )
    assert quote_res.status_code == 200, quote_res.text
    quote_json = quote_res.json()
    assert quote_json["payment_split"]["is_balanced"] is True
    assert quote_json["payment_split"]["cash_total_cents"] == 20_000
    assert quote_json["cash_tender"] == {
        "received_cents": 50_000,
        "change_cents": 30_000,
        "shortfall_cents": 0,
        "can_confirm": True,
    }

    # Payment preview on persisted order
    prev = client.post(
        path + "/payment-preview",
        headers=_admin_headers(),
        json={
            "payments": [
                {"method": "debit_card", "amount_cents": 27_500},
                {"method": "cash", "amount_cents": 20_000},
            ],
            "received_cash": "199.99",
        },
    )
    assert prev.status_code == 200, prev.text
    assert prev.json()["cash_tender"] == {
        "received_cents": 19_999,
        "change_cents": 0,
        "shortfall_cents": 1,
        "can_confirm": False,
    }

    # Reject >2 decimals
    too_many_decimals = client.post(
        path + "/payment-preview",
        headers=_admin_headers(),
        json={
            "payments": [
                {"method": "debit_card", "amount_cents": 27_500},
                {"method": "cash", "amount_cents": 20_000},
            ],
            "received_cash": "200.005",
        },
    )
    assert too_many_decimals.status_code == 409
    assert too_many_decimals.json()["detail"]["code"] == "cash_received_invalid"

    # Reject received_cash when no leg is cash
    no_cash_tender = client.post(
        path + "/payments",
        headers={**_admin_headers(), "Idempotency-Key": "mixed-no-cash-tender-001"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "debit_card", "amount_cents": 27_500},
                {"method": "transfer", "amount_cents": 20_000},
            ],
            "received_cash": "100.00",
        },
    )
    assert no_cash_tender.status_code == 409
    assert no_cash_tender.json()["detail"]["code"] == "cash_received_invalid"

    # Reject insufficient cash relative to combined cash legs (20000)
    short_cash = client.post(
        path + "/payments",
        headers={**_admin_headers(), "Idempotency-Key": "mixed-short-cash-001"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "debit_card", "amount_cents": 27_500},
                {"method": "cash", "amount_cents": 10_000},
                {"method": "cash", "amount_cents": 10_000},
            ],
            "received_cash": "199.99",
        },
    )
    assert short_cash.status_code == 409
    assert short_cash.json()["detail"]["code"] == "cash_received_insufficient"


def test_mixed_payment_idempotency_conflict_and_blind_receipt(cash_world: CashWorld) -> None:
    """TDD-TC-499 (SQLite): exact replay, conflicts on any leg change, closed blind receipt."""
    with cash_world.sessions() as session:
        for code in ("orders.create", "orders.read", "payments.confirm", "cash.shift.open"):
            grant_permission(session, cash_world.roles["cashier"], code)
        session.commit()

    open_res = cash_world.client.post(
        "/api/v2/cash/shifts/open",
        json={"branch_id": BRANCH_A, "register_id": "CAJA-01", "opening_cash_cents": 10_000},
        headers=cash_world.headers("cashier", key="mixed-open-shift-001"),
    )
    assert open_res.status_code == 200, open_res.text

    # Seed burger/product and active warehouse/recipe in cash_world
    with cash_world.sessions() as session:
        prod_id = _seed_cashworld_product(
            session,
            suffix="mixed",
            name="Jugo Verde",
            sku="JUGO-MIX",
            station="drinks",
            price_cents=10_000,
        )
        session.commit()

    order = cash_world.client.post(
        "/api/v1/orders",
        headers=cash_world.headers("cashier", key="mixed-create-order-001"),
        json={"register_id": "CAJA-01", "lines": [{"product_id": prod_id, "quantity": 1}]},
    )
    assert order.status_code == 200, order.text
    order_id = order.json()["id"]

    body = {
        "register_id": "CAJA-01",
        "payments": [
            {"method": "cash", "amount_cents": 4_000},
            {"method": "credit_card", "amount_cents": 6_000},
        ],
        "received_cash": "50.00",
    }
    first = cash_world.client.post(
        f"/api/v1/orders/{order_id}/payments",
        headers=cash_world.headers("cashier", key="mixed-replay-key-001"),
        json=body,
    )
    assert first.status_code == 200, first.text
    assert first.json()["projection"] == "operational"
    assert "cents" not in first.text

    replay = cash_world.client.post(
        f"/api/v1/orders/{order_id}/payments",
        headers=cash_world.headers("cashier", key="mixed-replay-key-001"),
        json=body,
    )
    assert replay.status_code == 200
    assert replay.json() == first.json()

    # Modifying leg order, amounts, methods, or received_cash with same key triggers conflict
    mutated_bodies = [
        {**body, "payments": list(reversed(body["payments"]))},
        {
            **body,
            "payments": [
                {"method": "cash", "amount_cents": 5_000},
                {"method": "credit_card", "amount_cents": 5_000},
            ],
        },
        {
            **body,
            "payments": [
                {"method": "cash", "amount_cents": 4_000},
                {"method": "debit_card", "amount_cents": 6_000},
            ],
        },
        {**body, "received_cash": "100.00"},
    ]
    for mutated in mutated_bodies:
        conflict = cash_world.client.post(
            f"/api/v1/orders/{order_id}/payments",
            headers=cash_world.headers("cashier", key="mixed-replay-key-001"),
            json=mutated,
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["detail"]["code"] == "payment_idempotency_conflict"

    # Competing key gets payment_already_confirmed
    competing = cash_world.client.post(
        f"/api/v1/orders/{order_id}/payments",
        headers=cash_world.headers("cashier", key="mixed-competing-key-001"),
        json=body,
    )
    assert competing.status_code == 409
    assert competing.json()["detail"]["code"] == "payment_already_confirmed"


def test_mixed_payment_cash_cuts_blind_reconciliation_and_agent_tools(
    cash_world: CashWorld,
) -> None:
    """TDD-TC-500: shift cash, user cash cut, blind cash, daily recon & agent method totals."""
    with cash_world.sessions() as session:
        for code in (
            "orders.create",
            "orders.read",
            "payments.confirm",
            "cash.shift.open",
            "cash.shift.close",
            "cash.cut.create",
            "reports.sales.read",
        ):
            grant_permission(session, cash_world.roles["cashier"], code)
        grant_permission(session, cash_world.roles["owner"], "admin.manage")
        grant_permission(session, cash_world.roles["owner"], "reports.sales.read")
        prod_id = _seed_cashworld_product(
            session,
            suffix="recon",
            name="Bowl",
            sku="BOWL-RECON",
            station="kitchen",
            price_cents=50_000,
        )
        session.commit()

    cash_world.client.put(
        "/api/v2/cash/denominations",
        json={"use_standard_mxn": True},
        headers=cash_world.headers("owner"),
    )
    shift_res = cash_world.client.post(
        "/api/v2/cash/shifts/open",
        json={"branch_id": BRANCH_A, "register_id": "CAJA-MIX", "opening_cash_cents": 10_000},
        headers=cash_world.headers("cashier", key="recon-open-shift"),
    )
    assert shift_res.status_code == 200
    shift_id = str(shift_res.json()["resource_id"])

    order = cash_world.client.post(
        "/api/v1/orders",
        headers=cash_world.headers("cashier", key="recon-order-001"),
        json={"register_id": "CAJA-MIX", "lines": [{"product_id": prod_id, "quantity": 1}]},
    )
    assert order.status_code == 200
    order_id = order.json()["id"]

    pay_res = cash_world.client.post(
        f"/api/v1/orders/{order_id}/payments",
        headers=cash_world.headers("cashier", key="recon-pay-001"),
        json={
            "register_id": "CAJA-MIX",
            "payments": [
                {"method": "cash", "amount_cents": 20_000},
                {"method": "debit_card", "amount_cents": 15_000},
                {"method": "credit_card", "amount_cents": 10_000},
                {"method": "transfer", "amount_cents": 5_000},
            ],
            "received_cash": "200.00",
        },
    )
    assert pay_res.status_code == 200, pay_res.text

    with cash_world.sessions() as session:
        expected = ops.calculate_expected_cash(session, shift_id)
        assert expected["cash_payment_cents"] == 20_000
        assert expected["expected_cash_cents"] == 30_000
        shift_row = (
            session.execute(
                sa.select(models.cash_shifts).where(models.cash_shifts.c.id == shift_id)
            )
            .mappings()
            .one()
        )
        summary = ops._cash_summary_for_shift(session, dict(shift_row))
        assert summary["cash_payment_cents"] == 20_000
        assert summary["payment_total_cents"] == 50_000
        assert summary["sales_total_cents"] == 50_000
        assert summary["closed_order_count"] == 1
        assert summary["confirmed_payment_count"] == 4

        branch_tz = (
            session.scalar(
                sa.select(models.branches.c.timezone).where(models.branches.c.id == BRANCH_A)
            )
            or "America/Mazatlan"
        )
        opened_at = shift_row["opened_at"]
        opened_utc = (
            opened_at.replace(tzinfo=UTC)
            if opened_at.tzinfo is None
            else opened_at.astimezone(UTC)
        )
        today_str = opened_utc.astimezone(ZoneInfo(str(branch_tz))).strftime("%Y-%m-%d")
        daily = get_branch_daily_reconciliation(session, BRANCH_A, today_str, OWNER_ID)
        assert daily["balance"]["total_sales_with_tax"] == Decimal("500.00")
        assert daily["balance"]["card_payments"] == Decimal("250.00")
        assert daily["balance"]["transfer_payments"] == Decimal("50.00")
        assert daily["balance"]["expected_cash_in_register"] == Decimal("300.00")

    close_res = cash_world.client.post(
        f"/api/v2/cash/shifts/{shift_id}/close-operationally",
        json={},
        headers=cash_world.headers("cashier", key="recon-close-shift"),
    )
    assert close_res.status_code == 200, close_res.text

    with cash_world.sessions() as session:
        shift_detail = (
            session.execute(
                sa.select(models.cash_shifts).where(models.cash_shifts.c.id == shift_id)
            )
            .mappings()
            .one()
        )
        closed_at = session.scalar(
            sa.select(models.cash_shift_closures.c.closed_at).where(
                models.cash_shift_closures.c.cash_shift_id == shift_id
            )
        )
        assert closed_at is not None
        opened_at = shift_detail["opened_at"]
        cut_created = ops.UserCashCutService(session).create(
            {
                "branch_id": BRANCH_A,
                "register_id": "CAJA-MIX",
                "cash_shift_id": shift_id,
                "cashier_user_id": CASHIER_ID,
                "period_start": (
                    opened_at.replace(tzinfo=UTC)
                    if opened_at.tzinfo is None
                    else opened_at.astimezone(UTC)
                ).isoformat(),
                "period_end": (
                    closed_at.replace(tzinfo=UTC)
                    if closed_at.tzinfo is None
                    else closed_at.astimezone(UTC)
                ).isoformat(),
            },
            "recon-cut-create",
            CASHIER_ID,
        )
        cut_id = str(cut_created["resource_id"])

    draft = cash_world.client.put(
        f"/api/v2/cash/user-cuts/{cut_id}/declaration-draft",
        json={
            "denominations": [{"denomination_cents": 10_000, "piece_count": 3}],
            "payment_methods": {
                "debit": {"declared_cents": 15_000, "voucher_count": 1},
                "credit": {"declared_cents": 10_000, "voucher_count": 1},
                "transfer": {"declared_cents": 5_000, "voucher_count": 1},
                "platform": {"declared_cents": 0, "voucher_count": 0},
            },
        },
        headers=cash_world.headers("cashier"),
    )
    assert draft.status_code == 200, draft.text
    confirm_decl = cash_world.client.post(
        f"/api/v2/cash/user-cuts/{cut_id}/counted-cash",
        json={
            "denominations": [{"denomination_cents": 10_000, "piece_count": 3}],
            "payment_methods": {
                "debit": {"declared_cents": 15_000, "voucher_count": 1},
                "credit": {"declared_cents": 10_000, "voucher_count": 1},
                "transfer": {"declared_cents": 5_000, "voucher_count": 1},
                "platform": {"declared_cents": 0, "voucher_count": 0},
            },
            "version": 1,
        },
        headers=cash_world.headers("cashier", key="recon-decl-confirm"),
    )
    assert confirm_decl.status_code == 200, confirm_decl.text
    finalized = cash_world.client.post(
        f"/api/v2/cash/user-cuts/{cut_id}/finalize",
        json={"version": int(confirm_decl.json()["version"])},
        headers=cash_world.headers("owner", key="recon-cut-finalize"),
    )
    assert finalized.status_code == 200, finalized.text

    with cash_world.sessions() as session:
        cut_ops = list(
            session.execute(
                sa.select(models.user_cash_cut_operations).where(
                    models.user_cash_cut_operations.c.cash_cut_id == cut_id
                )
            ).mappings()
        )
        assert [
            op["signed_amount_cents"] for op in cut_ops if op["operation_type"] == "PAYMENT"
        ] == [20_000]
        recons = {
            row["payment_method"]: dict(row)
            for row in session.execute(
                sa.select(models.user_cash_cut_method_reconciliations).where(
                    models.user_cash_cut_method_reconciliations.c.cash_cut_id == cut_id
                )
            ).mappings()
        }
        assert (
            recons["cash"]["expected_cents"] == 30_000
            and recons["cash"]["difference_cents"] == 0
        )
        assert (
            recons["debit"]["expected_cents"] == 15_000
            and recons["debit"]["difference_cents"] == 0
        )
        assert (
            recons["credit"]["expected_cents"] == 10_000
            and recons["credit"]["difference_cents"] == 0
        )
        assert (
            recons["transfer"]["expected_cents"] == 5_000
            and recons["transfer"]["difference_cents"] == 0
        )

    # Agent Tools get_agent_payments_by_method attributes each leg to its real method
    agent_factory = _agent_factory()
    inside = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    with agent_factory() as session:
        session.execute(
            models.cash_shifts.insert().values(
                id="018f6f73-2d0a-74f0-8f1c-00000000e000",
                organization_id=ops.ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                register_code="AGENT-MIX",
                status="OPEN",
                opening_cash_cents=0,
                opened_at=inside,
                created_at=inside,
            )
        )
        oid = "018f6f73-2d0a-74f0-8f1c-00000000e101"
        p0 = "018f6f73-2d0a-74f0-8f1c-00000000e201"
        p1 = "018f6f73-2d0a-74f0-8f1c-00000000e202"
        session.execute(
            models.orders.insert().values(
                id=oid,
                organization_id=ops.ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                cash_shift_id="018f6f73-2d0a-74f0-8f1c-00000000e000",
                folio="AGENT-MIX-1",
                channel="POS",
                status="CLOSED",
                total_cents=50_000,
                currency="MXN",
                created_at=inside,
            )
        )
        session.execute(
            models.payments.insert(),
            [
                {
                    "id": p0,
                    "organization_id": ops.ORGANIZATION_ID,
                    "branch_id": BRANCH_ID,
                    "order_id": oid,
                    "cash_shift_id": "018f6f73-2d0a-74f0-8f1c-00000000e000",
                    "settlement_group_id": p0,
                    "leg_index": 0,
                    "method": "cash",
                    "status": "CONFIRMED",
                    "amount_cents": 20_000,
                    "currency": "MXN",
                    "confirmed_at": inside,
                    "created_at": inside,
                },
                {
                    "id": p1,
                    "organization_id": ops.ORGANIZATION_ID,
                    "branch_id": BRANCH_ID,
                    "order_id": oid,
                    "cash_shift_id": "018f6f73-2d0a-74f0-8f1c-00000000e000",
                    "settlement_group_id": p0,
                    "leg_index": 1,
                    "method": "debit_card",
                    "status": "CONFIRMED",
                    "amount_cents": 30_000,
                    "currency": "MXN",
                    "confirmed_at": inside,
                    "created_at": inside,
                },
            ],
        )
        session.execute(
            models.sales_operation_snapshots.insert().values(
                id="018f6f73-2d0a-74f0-8f1c-00000000e301",
                organization_id=ops.ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                payment_id=p0,
                order_id=oid,
                cash_shift_id="018f6f73-2d0a-74f0-8f1c-00000000e000",
                register_code_snapshot="AGENT-MIX",
                folio_snapshot="AGENT-MIX-1",
                service_type_snapshot="dine-in",
                currency="MXN",
                gross_cents=50_000,
                net_cents=50_000,
                discount_cents=0,
                courtesy_cents=0,
                tax_cents=0,
                quality_status="captured",
                confirmed_at=inside,
                created_at=inside,
            )
        )
        session.commit()
    agent_cli = _agent_client(agent_factory)
    agent_res = agent_cli.get(
        "/api/v1/agent-tools/payments/by-method",
        params={
            "branch_id": BRANCH_ID,
            "from_utc": "2026-10-11T07:00:00Z",
            "to_utc": "2026-10-12T07:00:00Z",
        },
        headers=_agent_headers(agent_cli, ["agent.sales.read", "agent.payment_methods.read"]),
    )
    assert agent_res.status_code == 200, agent_res.text
    agent_data = agent_res.json()
    assert agent_data["order_count"] == 1
    assert agent_data["totals_by_currency"] == [
        {"currency": "MXN", "net_cents": 50_000, "operation_count": 2}
    ]
    by_method = {row["method"]: row for row in agent_data["methods"]}
    assert by_method["cash"]["net_cents"] == 20_000
    assert by_method["debit_card"]["net_cents"] == 30_000


def test_mixed_payment_reopen_correction_and_fiscal_eligibility() -> None:
    """TDD-TC-501: post-payment reopen correction calculates delta against sum of all legs."""
    from test_cash_ledger import _new_session

    engine, session = _new_session()
    try:
        _actors(session)
        order_id = "018f6f73-2d0a-74f0-8f1c-000000009599"
        p0 = "018f6f73-2d0a-74f0-8f1c-000000009690"
        p1 = "018f6f73-2d0a-74f0-8f1c-000000009691"
        session.execute(
            models.orders.insert().values(
                id=order_id,
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                cash_shift_id=SHIFT_ID,
                folio="COR-MIX-1",
                channel="POS",
                status="CLOSED",
                total_cents=500,
                currency="MXN",
                order_type="takeout",
                version=1,
                created_at=NOW,
                accepted_at=NOW,
            )
        )
        session.execute(
            models.payments.insert().values(
                id=p0,
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                order_id=order_id,
                cash_shift_id=SHIFT_ID,
                settlement_group_id=p0,
                leg_index=0,
                method="cash",
                status="CONFIRMED",
                amount_cents=200,
                currency="MXN",
                confirmed_at=NOW,
                created_at=NOW,
            )
        )
        line_id, task_id = _production_fixture(session, order_id, "PENDING", quantity=2)
        session.execute(
            models.payments.insert().values(
                id=p1,
                organization_id=ORG_ID,
                branch_id=BRANCH_A,
                order_id=order_id,
                cash_shift_id=SHIFT_ID,
                settlement_group_id=p0,
                leg_index=1,
                method="debit_card",
                status="CONFIRMED",
                amount_cents=300,
                currency="MXN",
                confirmed_at=NOW,
                created_at=NOW,
            )
        )
        session.commit()
        req = _approved_production_request(session, order_id, "mixed")
        applied = ops.apply_order_reopen_request(
            session,
            str(req["id"]),
            {
                "expected_order_version": 1,
                "lines": [{"source_line_id": line_id, "quantity": 1}],
                "production_dispositions": [],
                "settlement_method": "cash",
                "settlement_evidence_refs": [],
                "register_id": "CAJA-01",
            },
            "cor-mix-apply-001",
            OWNER_ID,
        )
        assert applied["settlement_delta_cents"] == -250
        assert applied["correction"]["corrected_total_cents"] == 250
        assert applied["payment_adjustment"]["adjustment_type"] == "REFUND"
        assert applied["payment_adjustment"]["amount_cents"] == 250

        snap = payment_snapshot(session, ORG_ID, BRANCH_A, order_id)
        assert snap.total_cents == 250
        assert snap.paid_cents == 250
        assert snap.payment_ids == (p0, p1)
    finally:
        session.close()
        engine.dispose()


def test_sat_forma_pago_rule_single_mixed_tie_break_and_invoicing(monkeypatch: Any) -> None:
    """TDD-TC-502: SAT CFDI 4.0 FormaPago largest net grouped amount + deterministic tie-break."""
    assert map_method_to_sat_code("cash") == "01"
    assert map_method_to_sat_code("transfer") == "03"
    assert map_method_to_sat_code("credit_card") == "04"
    assert map_method_to_sat_code("debit_card") == "28"
    assert map_method_to_sat_code("card") == "28"

    with pytest.raises(ops.BusinessError) as bad_method:
        map_method_to_sat_code("crypto")
    assert bad_method.value.code == "fiscal_payment_method_unknown"

    # Largest single / grouped SAT key wins
    assert (
        select_sat_payment_form(
            [
                {"method": "cash", "amount_cents": 20_000},
                {"method": "debit_card", "amount_cents": 30_000},
            ]
        )
        == "28"
    )
    assert (
        select_sat_payment_form(
            [
                {"method": "credit_card", "amount_cents": 20_000},
                {"method": "credit_card", "amount_cents": 20_000},
                {"method": "cash", "amount_cents": 30_000},
            ]
        )
        == "04"
    )
    # Deterministic tie-break: 03 > 04 > 28 > 31 > 01
    assert (
        select_sat_payment_form(
            [
                {"method": "cash", "amount_cents": 25_000},
                {"method": "debit_card", "amount_cents": 25_000},
            ]
        )
        == "28"
    )
    assert (
        select_sat_payment_form(
            [
                {"method": "debit_card", "amount_cents": 25_000},
                {"method": "credit_card", "amount_cents": 25_000},
            ]
        )
        == "04"
    )
    assert (
        select_sat_payment_form(
            [
                {"method": "credit_card", "amount_cents": 25_000},
                {"method": "transfer", "amount_cents": 25_000},
            ]
        )
        == "03"
    )
    # Adjustments adjust net amounts per SAT code before selecting winner
    assert (
        select_sat_payment_form(
            [
                {"method": "cash", "amount_cents": 30_000},
                {"method": "debit_card", "amount_cents": 20_000},
            ],
            adjustments=[{"adjustment_type": "REFUND", "method": "cash", "amount_cents": 15_000}],
        )
        == "28"
    )

    # Integration with InvoicingService (self-invoice receipt, direct issue, fiscal command)
    client = _client_with_seeded_database()
    encryption_environment(monkeypatch)
    seen_receipts: list[dict[str, Any]] = []
    seen_invoices: list[dict[str, Any]] = []

    class FakePac:
        def create_receipt(self, payload: dict[str, Any]) -> dict[str, Any]:
            seen_receipts.append(payload)
            return {"id": "rcpt-1", "key": "KEY1", "self_invoice_url": "https://pac.test/r/1"}

        def create_invoice(self, payload: dict[str, Any]) -> dict[str, Any]:
            seen_invoices.append(payload)
            return {"id": "inv-1", "uuid": str(uuid4()), "folio_number": "1001"}

    monkeypatch.setattr(InvoicingService, "get_client", lambda *_args: FakePac())
    factory = _test_session_factory(client)
    with factory() as session:
        for perm in ("invoicing.config.manage", "invoicing.receipt.create", "invoicing.issue"):
            pid = str(uuid4())
            session.execute(
                models.permissions.insert().values(
                    id=pid, code=perm, description=perm, created_at=datetime.now(UTC)
                )
            )
            role_id = session.scalar(
                sa.select(models.user_roles.c.role_id).where(
                    models.user_roles.c.user_id == ADMIN_USER_ID
                )
            )
            session.execute(
                models.role_permissions.insert().values(role_id=role_id, permission_id=pid)
            )
        legal_id = session.scalar(
            sa.select(models.branches.c.legal_entity_id).where(models.branches.c.id == BRANCH_ID)
        )
        session.execute(
            models.legal_entities.update()
            .where(models.legal_entities.c.id == legal_id)
            .values(tax_id="KIW210101ABC")
        )
        session.commit()
        configure_issuer(session, ADMIN_USER_ID, BRANCH_ID)

    # Order 1: intent is cash, but actual confirmed split is 3000 cash + 6500 debit_card -> "28"
    order1 = _create_order(client, qty=1)
    pay1 = client.post(
        f"/api/v1/orders/{order1['id']}/payments",
        headers={**_admin_headers(), "Idempotency-Key": "sat-order-1-pay"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "cash", "amount_cents": 3_000},
                {"method": "debit_card", "amount_cents": 6_500},
            ],
        },
    )
    assert pay1.status_code == 200, pay1.text

    # Order 2: 9500 transfer -> "03"; combined with Order 1 (6500 debit vs 9500 transfer
    # vs 3000 cash) -> "03"
    order2 = _create_order(client, qty=1)
    pay2 = client.post(
        f"/api/v1/orders/{order2['id']}/payments",
        headers={**_admin_headers(), "Idempotency-Key": "sat-order-2-pay"},
        json={
            "register_id": "CAJA-01",
            "payments": [{"method": "transfer", "amount_cents": 9_500}],
        },
    )
    assert pay2.status_code == 200, pay2.text

    receipt_res = client.post(
        f"/api/v1/invoicing/orders/{order1['id']}/receipt", headers=_admin_headers()
    )
    assert receipt_res.status_code == 200, receipt_res.text
    assert seen_receipts[-1]["payment_form"] == "28"
    assert receipt_res.json()["payment_form"] == "28"

    invoice_res = client.post(
        "/api/v1/invoicing/invoices/issue",
        headers=_admin_headers(),
        json={
            "order_ids": [order1["id"], order2["id"]],
            "branch_id": BRANCH_ID,
            "receptor": {
                "rfc": "XAXX010101000",
                "legal_name": "PUBLICO EN GENERAL",
                "zip": "80000",
                "tax_system": "616",
                "use": "S01",
                "payment_form": "auto",
                "payment_method": "PUE",
            },
        },
    )
    assert invoice_res.status_code == 200, invoice_res.text
    assert seen_invoices[-1]["payment_form"] == "03"

    # Fiscal command preparation seals resolved SAT payment_form when payment_form == "auto"
    order3 = _create_order(client, qty=1)
    client.post(
        f"/api/v1/orders/{order3['id']}/payments",
        headers={**_admin_headers(), "Idempotency-Key": "sat-order-3-pay"},
        json={
            "register_id": "CAJA-01",
            "payments": [
                {"method": "cash", "amount_cents": 4_750},
                {"method": "credit_card", "amount_cents": 4_750},
            ],
        },
    )
    with factory() as session:
        assert (
            resolve_sat_payment_form_for_orders(
                session, ops.ORGANIZATION_ID, BRANCH_ID, [order3["id"]]
            )
            == "04"
        )
        prep = fiscal_commands.prepare_issue(
            session,
            ops.ORGANIZATION_ID,
            BRANCH_ID,
            [order3["id"]],
            {
                "rfc": "XAXX010101000",
                "legal_name": "PUBLICO EN GENERAL",
                "zip": "80000",
                "tax_system": "616",
                "use": "S01",
                "payment_form": "auto",
                "payment_method": "PUE",
            },
            actor=ADMIN_USER_ID,
            idempotency_key="fiscal-sat-auto-cmd-001",
        )
        row = (
            session.execute(
                sa.select(models.fiscal_commands).where(models.fiscal_commands.c.id == prep["id"])
            )
            .mappings()
            .one()
        )
        unsealed = fiscal_commands.read_private_snapshot(dict(row))
        assert unsealed["resolved_payment_form"] == "04"


def test_migration_0110_ticket_projection_and_gateway_offline_parity(tmp_path: Path) -> None:
    """TDD-TC-503 (SQLite): 0110 roundtrip/block, ticket v2 schema, gateway offline mixed pay."""
    db_path = tmp_path / "m0110.db"
    env = {**os.environ, "RESTAURANTOS_DATABASE_URL": f"sqlite+pysqlite:///{db_path}"}

    def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
            cwd=ROOT / "apps" / "api",
            env=env,
            capture_output=True,
            text=True,
        )

    assert run_alembic("upgrade", "0110_mixed_payments_atomic").returncode == 0
    # Downgrade allowed when no mixed payment history exists
    down = run_alembic("downgrade", "0109_purchase_general_discount")
    assert down.returncode == 0, down.stdout + down.stderr
    assert run_alembic("upgrade", "0110_mixed_payments_atomic").returncode == 0

    conn = sqlite3.connect(db_path)
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(payments)")}
        assert {"settlement_group_id", "leg_index"}.issubset(cols)
        now_s = datetime.now(UTC).isoformat()
        conn.execute(
            "INSERT INTO organizations (id, name, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("org-m", "Org", "active", now_s, now_s),
        )
        conn.execute(
            "INSERT INTO legal_entities (id, organization_id, name, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("le-m", "org-m", "LE", now_s, now_s),
        )
        conn.execute(
            "INSERT INTO business_units "
            "(id, organization_id, legal_entity_id, name, code, unit_type, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("bu-m", "org-m", "le-m", "BU", "BU", "restaurant", now_s, now_s),
        )
        conn.execute(
            "INSERT INTO branches "
            "(id, organization_id, legal_entity_id, business_unit_id, name, code, status, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("br-m", "org-m", "le-m", "bu-m", "Br", "B1", "active", now_s, now_s),
        )
        conn.execute(
            "INSERT INTO cash_shifts "
            "(id, organization_id, branch_id, register_code, status, opening_cash_cents, "
            "opened_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("sh-m", "org-m", "br-m", "C1", "OPEN", 0, now_s, now_s),
        )
        conn.execute(
            "INSERT INTO orders "
            "(id, organization_id, branch_id, cash_shift_id, folio, channel, status, "
            "total_cents, currency, order_type, version, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "or-m",
                "org-m",
                "br-m",
                "sh-m",
                "F-1",
                "POS",
                "ACCEPTED",
                500,
                "MXN",
                "dine-in",
                1,
                now_s,
            ),
        )
        conn.execute(
            "INSERT INTO payments "
            "(id, organization_id, branch_id, order_id, cash_shift_id, settlement_group_id, "
            "leg_index, method, status, amount_cents, currency, confirmed_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "p-0",
                "org-m",
                "br-m",
                "or-m",
                "sh-m",
                "p-0",
                0,
                "cash",
                "CONFIRMED",
                200,
                "MXN",
                now_s,
                now_s,
            ),
        )
        conn.execute(
            "INSERT INTO payments "
            "(id, organization_id, branch_id, order_id, cash_shift_id, settlement_group_id, "
            "leg_index, method, status, amount_cents, currency, confirmed_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "p-1",
                "org-m",
                "br-m",
                "or-m",
                "sh-m",
                "p-0",
                1,
                "debit_card",
                "CONFIRMED",
                300,
                "MXN",
                now_s,
                now_s,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    blocked = run_alembic("downgrade", "0109_purchase_general_discount")
    assert blocked.returncode != 0
    assert "0110 downgrade blocked" in (blocked.stdout + blocked.stderr)

    # Print ticket payload v2 includes payments while kitchen stays free of money
    ticket_schema = json.loads(
        (ROOT / "packages/contracts/schemas/print-ticket-payload-v2.schema.json").read_text(
            encoding="utf-8"
        )
    )
    raw_ticket = {
        "copy": "customer",
        "folio": "T-MIX-1",
        "total_cents": 500,
        "payment_id": "p-0",
        "payments": [
            {"id": "p-0", "method": "cash", "amount_cents": 200},
            {"id": "p-1", "method": "debit_card", "amount_cents": 300},
        ],
        "cash_tender": {
            "received_cents": 500,
            "change_cents": 300,
            "shortfall_cents": 0,
            "can_confirm": True,
        },
        "lines": [
            {
                "product_name": "Bowl",
                "quantity": 1,
                "line_total_cents": 500,
                "station": "kitchen",
                "selected_modifiers": [],
            }
        ],
    }
    projected_ticket = project_payload("ticket", raw_ticket)
    jsonschema.validate(projected_ticket, ticket_schema)
    assert len(projected_ticket["payments"]) == 2
    projected_kitchen = project_payload(
        "kitchen",
        {**raw_ticket, "copy": "kitchen"},
    )
    assert "payments" not in projected_kitchen and "cents" not in json.dumps(projected_kitchen)

    # Edge gateway offline runtime + sync to central preserves mixed payment legs
    source_engine, source, _catalog, _seed = _bundle_source()
    central_key, device_key = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    now = datetime.now(UTC).replace(microsecond=0)
    try:
        role_id = source.scalar(
            sa.select(models.user_roles.c.role_id).where(models.user_roles.c.user_id == ACTOR)
        )
        perm_id = str(uuid4())
        source.execute(
            models.permissions.insert().values(
                id=perm_id,
                code="payments.confirm",
                description="payments.confirm",
                created_at=now,
            )
        )
        source.execute(
            models.role_permissions.insert().values(role_id=role_id, permission_id=perm_id)
        )
        source.commit()
        catalog = build_catalog_snapshot(source, organization_id=ORG_ID, branch_id=BRANCH_A)
        seed = build_operational_seed(
            source, organization_id=ORG_ID, branch_id=BRANCH_A, actor_ids=[ACTOR]
        )
        manifest = {
            "schema_version": "ord-off/v1",
            "organization_id": ORG_ID,
            "branch_id": BRANCH_A,
            "device_id": "018f6f73-2d0a-74f0-8f1c-00000000ee01",
            "bundle_id": str(uuid4()),
            "lease_epoch": 1,
            "issued_at": int(now.timestamp()),
            "expires_at": int((now + timedelta(hours=2)).timestamp()),
        }
        bundle = sign_bundle(
            {"manifest": manifest, "catalog": catalog, "operational_seed": seed},
            central_key,
            kid="central",
        )
        gw_dir = tmp_path / "gw"
        gw_dir.mkdir(exist_ok=True)
        gw_dir.chmod(0o700)
        config = _runtime_config(gw_dir, central_key, device_key, bundle)
        token = _order_grant(
            central_key,
            manifest=bundle["manifest"],
            bundle_hash=bundle["hash"],
            now=now,
        )
        runtime = create_gateway_runtime(
            config, client_factory=_GatewayHttpClient, worker_interval_seconds=60
        )
        with TestClient(runtime.app) as gw_client:
            headers_create = {
                "Authorization": f"Offline {token}",
                "Idempotency-Key": "gw-mixed-create-001",
            }
            quote_gw = gw_client.post(
                "/api/v1/local/order-api/orders/quote",
                headers=headers_create,
                json={
                    "lines": [{"product_id": COMBO, "quantity": 1}],
                    "payments": [
                        {"method": "cash", "amount_cents": 5_900},
                        {"method": "debit_card", "amount_cents": 10_000},
                    ],
                    "received_cash": "100.00",
                },
            )
            assert quote_gw.status_code == 200, quote_gw.text
            assert quote_gw.json()["payment_split"]["is_balanced"] is True
            assert quote_gw.json()["cash_tender"]["change_cents"] == 4_100

            created = gw_client.post(
                "/api/v1/local/order-api/orders",
                headers=headers_create,
                json={"lines": [{"product_id": COMBO, "quantity": 1}], "register_id": "CAJA-01"},
            )
            assert created.status_code == 200, created.text
            gw_order_id = created.json()["id"]

            preview_gw = gw_client.post(
                f"/api/v1/local/order-api/orders/{gw_order_id}/payment-preview",
                headers=headers_create,
                json={
                    "payments": [
                        {"method": "cash", "amount_cents": 5_900},
                        {"method": "debit_card", "amount_cents": 10_000},
                    ],
                    "received_cash": "100.00",
                },
            )
            assert preview_gw.status_code == 200, preview_gw.text
            assert preview_gw.json()["is_balanced"] is True
            assert preview_gw.json()["cash_tender"]["change_cents"] == 4_100

            pay_gw = gw_client.post(
                f"/api/v1/local/order-api/orders/{gw_order_id}/payments",
                headers={
                    "Authorization": f"Offline {token}",
                    "Idempotency-Key": "gw-mixed-pay-001",
                },
                json={
                    "register_id": "CAJA-01",
                    "payments": [
                        {"method": "cash", "amount_cents": 5_900},
                        {"method": "debit_card", "amount_cents": 10_000},
                    ],
                    "received_cash": "100.00",
                },
            )
            assert pay_gw.status_code == 200, pay_gw.text
            assert len(pay_gw.json()["payments"]) == 2

            with Session(runtime.order_service.outbox.engine) as outbox_session:
                envelopes = [
                    row["envelope"]
                    for row in outbox_session.execute(
                        sa.text(
                            "SELECT envelope FROM local_order_commands ORDER BY local_sequence"
                        )
                    ).mappings()
                ]
            parsed_envs = [
                json.loads(env) if isinstance(env, str) else env for env in envelopes
            ]
            assert len(parsed_envs) == 2
            assert parsed_envs[1]["command_type"] == "pay"
            assert parsed_envs[1]["payload"]["payments"] == [
                {"method": "cash", "amount_cents": 5_900},
                {"method": "debit_card", "amount_cents": 10_000},
            ]

            # Replay both offline envelopes through central offline_orders dispatch
            from restaurant_os.order_execution import ExecutionContext, order_execution_context

            for env_item in parsed_envs:
                with order_execution_context(
                    ExecutionContext(
                        command_id=env_item["command_id"],
                        accepted_at=datetime.fromisoformat(
                            str(env_item["accepted_at"]).replace("Z", "+00:00")
                        ),
                        folio=f"B-CAJA-{env_item['local_sequence']}",
                        gateway_epoch=int(env_item["lease_epoch"]),
                        execution_mode="offline_reconcile",
                    )
                ):
                    offline_orders._execute_canonical_operation(source, env_item, ops)
            source.commit()
            central_payments = list(
                source.execute(
                    sa.select(models.payments)
                    .where(models.payments.c.order_id == gw_order_id)
                    .order_by(models.payments.c.leg_index)
                ).mappings()
            )
            assert len(central_payments) == 2
            assert [row["method"] for row in central_payments] == ["cash", "debit_card"]
            assert [row["amount_cents"] for row in central_payments] == [5_900, 10_000]
    finally:
        source.close()
        source_engine.dispose()
