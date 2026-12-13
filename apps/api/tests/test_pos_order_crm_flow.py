# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-pos-order-crm-tests-v1
# Phone numbers and credentials in this file are synthetic test fixtures scoped to tests.
"""TDD-TS-167 (TC-517..526): POS-ORDER-CRM-001 flow, cross-branch lookup & birthday."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from corte_ciego_fixtures import (
    BRANCH_B,
    ORG_ID,
    CashWorld,
    cash_world,
    grant_permission,
    ident,
)
from fastapi.testclient import TestClient
from restaurant_os import models
from restaurant_os.auth import create_session_token
from restaurant_os.branch_schedule import (
    default_branch_operating_hours,
    upsert_branch_operating_hours,
)
from restaurant_os.config import get_settings
from restaurant_os.customer_admin import delete_customer, merge_customers
from restaurant_os.operations import ORGANIZATION_ID, BusinessError
from sqlalchemy.pool import StaticPool
from test_mobile_customer_password import register
from test_mobile_customer_profile import BASE, HEADERS, client_with_mobile
from test_platform_api import (
    BRANCH_ID,
    _admin_headers,
    _client_with_seeded_database,
    _open_shift,
    _test_session_factory,
)

__all__ = ["cash_world"]

BURGER_ID = "018f6f73-2d0a-74f0-8f1c-000000000111"
SODA_ID = "018f6f73-2d0a-74f0-8f1c-000000000113"
FRIES_ID = "018f6f73-2d0a-74f0-8f1c-000000000112"
SECOND_BRANCH_ID = "018f6f73-2d0a-74f0-8f1c-000000000099"


def _seed_second_branch_and_actors(client: TestClient) -> dict[str, Any]:
    """Create second active branch, register, and role-scoped actors."""
    session_factory = _test_session_factory(client)
    now = datetime.now(timezone.utc)
    cashier_id = "user-pos-crm-cashier"
    cashier_role_id = "role-pos-crm-cashier"
    viewer_id = "user-pos-crm-viewer"
    viewer_role_id = "role-pos-crm-viewer"

    with session_factory() as session:
        branch_row = dict(
            session.execute(sa.select(models.branches).where(models.branches.c.id == BRANCH_ID))
            .mappings()
            .one()
        )
        branch_insert = {
            **branch_row,
            "id": SECOND_BRANCH_ID,
            "name": "Sucursal Chapultepec",
            "code": "CHAP",
            "timezone": "America/Mazatlan",
            "city": "Culiacán",
            "state": "Sinaloa",
            "status": "active",
            "created_at": now,
            "updated_at": now,
        }
        session.execute(models.branches.insert().values(**branch_insert))
        session.execute(
            models.warehouses.insert().values(
                id="wh-chap-099",
                organization_id=ORGANIZATION_ID,
                branch_id=SECOND_BRANCH_ID,
                name="Almacén Chapultepec",
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        for uid, rid, email, perms in (
            (
                cashier_id,
                cashier_role_id,
                "cashier-crm@kiwi.test",
                ("orders.create", "orders.read"),
            ),
            (viewer_id, viewer_role_id, "viewer-crm@kiwi.test", ("orders.read",)),
        ):
            session.execute(
                models.users.insert().values(
                    id=uid,
                    organization_id=ORGANIZATION_ID,
                    email=email,
                    display_name=email,
                    status="active",
                    created_at=now,
                    updated_at=now,
                )
            )
            session.execute(
                models.roles.insert().values(
                    id=rid,
                    organization_id=ORGANIZATION_ID,
                    name=f"Role {uid}",
                    scope="branch",
                    created_at=now,
                )
            )
            session.execute(
                models.user_roles.insert().values(
                    user_id=uid,
                    role_id=rid,
                    branch_id=SECOND_BRANCH_ID,
                )
            )
            for code in perms:
                perm_id = session.scalar(
                    sa.select(models.permissions.c.id).where(models.permissions.c.code == code)
                )
                if perm_id is None:
                    perm_id = str(uuid.uuid4())
                    session.execute(
                        models.permissions.insert().values(
                            id=perm_id, code=code, description=code, created_at=now
                        )
                    )
                session.execute(
                    models.role_permissions.insert().values(role_id=rid, permission_id=perm_id)
                )
        session.commit()

    secret = get_settings().secret_key
    cashier_token = create_session_token({"sub": cashier_id}, secret)
    viewer_token = create_session_token({"sub": viewer_id}, secret)
    return {
        "cashier_headers": {"Authorization": f"Bearer {cashier_token}"},
        "viewer_headers": {"Authorization": f"Bearer {viewer_token}"},
        "second_branch_id": SECOND_BRANCH_ID,
    }


def _next_open_weekday_10am(tz_name: str = "America/Mazatlan") -> datetime:
    tz = ZoneInfo(tz_name)
    now_local = datetime.now(tz)
    candidate = (now_local + timedelta(days=2)).replace(hour=10, minute=0, second=0, microsecond=0)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


def _make_customer_with_phone(
    client: TestClient,
    *,
    name: str,
    phone: str | None = "6671234567",
    birthday: dict[str, Any] | None = None,
    marketing_opt_in: bool | None = None,
    privacy_notice_accepted: bool | None = None,
    branch_id: str = BRANCH_ID,
) -> Any:
    body: dict[str, Any] = {
        "branch_id": branch_id,
        "name": name,
        "phones": [{"number": phone, "is_primary": True}] if phone else [],
    }
    if birthday is not None:
        body["birthday"] = birthday
    if marketing_opt_in is not None:
        body["marketing_opt_in"] = marketing_opt_in
    if privacy_notice_accepted is not None:
        body["privacy_notice_accepted"] = privacy_notice_accepted
    return client.post("/api/v1/customers", headers=_admin_headers(), json=body)


# ---------------------------------------------------------------------------
# TDD-TC-517: Phone uniqueness, birthday-requires-phone & cross-branch lookup
# ---------------------------------------------------------------------------


def test_tdd_tc_517_phone_uniqueness_birthday_guard_and_cross_branch_lookup(
    cash_world: CashWorld,
) -> None:
    client = _client_with_seeded_database()
    actors = _seed_second_branch_and_actors(client)

    first = _make_customer_with_phone(
        client,
        name="Ana López",
        phone="6671234567",
        birthday={"day": 15, "month": 6},
        marketing_opt_in=True,
        privacy_notice_accepted=True,
    )
    assert first.status_code == 200, first.text
    c1 = first.json()
    assert c1["marketing_opt_in"] is True
    assert c1["marketing_opt_in_at"] is not None
    assert c1["privacy_notice_accepted_at"] is not None

    # Duplicate phone rejected across normalized format variants (+52 / spaces / raw)
    dup = _make_customer_with_phone(client, name="Otra Persona", phone="+52 667 123 4567")
    assert dup.status_code == 409, dup.text
    assert dup.json()["detail"]["code"] == "customer_phone_already_exists"

    # Birthday cannot be saved without an active phone
    no_phone_bday = _make_customer_with_phone(
        client, name="Sin Celular", phone=None, birthday={"day": 10, "month": 4}
    )
    assert no_phone_bday.status_code == 422, no_phone_bday.text
    assert no_phone_bday.json()["detail"]["code"] == "customer_birthday_requires_phone"

    # Create a second customer with a different phone, then attempt to edit to c1's phone
    second = _make_customer_with_phone(client, name="Carlos Ruiz", phone="6672223344")
    assert second.status_code == 200, second.text
    c2 = second.json()
    edit_dup = client.put(
        f"/api/v1/customers/{c2['id']}",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "name": "Carlos Ruiz",
            "phones": [{"number": "6671234567", "is_primary": True}],
        },
    )
    assert edit_dup.status_code == 409, edit_dup.text
    assert edit_dup.json()["detail"]["code"] == "customer_phone_already_exists"

    # Deactivate c1 -> phone becomes claimable; claim on c2 -> reactivating c1 fails with 409
    deact = client.put(
        f"/api/v1/customers/{c1['id']}",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "status": "inactive"},
    )
    assert deact.status_code == 200, deact.text
    claim = client.put(
        f"/api/v1/customers/{c2['id']}",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "phones": [{"number": "6671234567", "is_primary": True}]},
    )
    assert claim.status_code == 200, claim.text
    reactivate = client.put(
        f"/api/v1/customers/{c1['id']}",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "status": "active"},
    )
    assert reactivate.status_code == 409, reactivate.text
    assert reactivate.json()["detail"]["code"] == "customer_phone_already_exists"

    # Cross-branch lookup from BRANCH B finds c2 (created in BRANCH A) with orders.create scope
    lookup = client.get(
        "/api/v1/pos/customers/lookup",
        params={"branch_id": actors["second_branch_id"], "phone": "6671234567"},
        headers=actors["cashier_headers"],
    )
    assert lookup.status_code == 200, lookup.text
    payload = lookup.json()
    assert payload["exact_match"] is not None
    assert payload["exact_match"]["id"] == c2["id"]
    for forbidden_key in ("order_summary", "customer_segment", "total_spent_cents"):
        assert forbidden_key not in payload["exact_match"]

    # Unauthorized viewer (orders.read only, no orders.create) or wrong branch is blocked (403)
    denied = client.get(
        "/api/v1/pos/customers/lookup",
        params={"branch_id": actors["second_branch_id"], "phone": "6671234567"},
        headers=actors["viewer_headers"],
    )
    assert denied.status_code == 403, denied.text

    # Also verify under active CORTE-CIEGO-001 blind-cash CashWorld:
    # - /api/v2/customers?branch_id=BRANCH_B stays isolated ([])
    # - /api/v1/pos/customers/lookup?branch_id=BRANCH_B finds without financial leaks
    with cash_world.sessions() as session:
        grant_permission(session, cash_world.roles["cashier"], "orders.create")
        role_b = ident("role:cashier-b")
        now = datetime.now(timezone.utc)
        session.execute(
            models.roles.insert().values(
                id=role_b,
                organization_id=ORG_ID,
                name="cashier-b",
                scope="branch",
                created_at=now,
            )
        )
        grant_permission(session, role_b, "orders.create")
        grant_permission(session, role_b, "orders.read")
        session.execute(
            models.user_roles.insert().values(
                user_id=cash_world.actors["cashier"],
                role_id=role_b,
                branch_id=BRANCH_B,
            )
        )
        session.execute(
            models.customer_phones.insert().values(
                id=ident("cw-phone-a"),
                customer_id=ident("customer"),
                captured_number="6679990001",
                normalized_number="+526679990001",
                status="active",
                is_primary=True,
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()

    v2_b = cash_world.client.get(
        "/api/v2/customers",
        params={"branch_id": BRANCH_B},
        headers=cash_world.headers("owner"),
    )
    assert v2_b.status_code == 200, v2_b.text
    assert v2_b.json()["items"] == []

    cw_lookup = cash_world.client.get(
        "/api/v1/pos/customers/lookup",
        params={"branch_id": BRANCH_B, "phone": "6679990001"},
        headers=cash_world.headers("cashier"),
    )
    assert cw_lookup.status_code == 200, cw_lookup.text
    match = cw_lookup.json()["exact_match"]
    assert match is not None
    assert match["id"] == ident("customer")
    assert "total_cents" not in cw_lookup.text
    assert "customer_segment" not in cw_lookup.text


# ---------------------------------------------------------------------------
# TDD-TC-518: Inline POS profile edit & consent tracking
# ---------------------------------------------------------------------------


def test_tdd_tc_518_pos_inline_profile_edit_and_mobile_identity_guard() -> None:
    client = client_with_mobile()
    actors = _seed_second_branch_and_actors(client)

    # Normal POS customer (without mobile identity): cashier edits profile + phone across branches
    plain = _make_customer_with_phone(client, name="Lucía Inicial", phone="6675551100").json()
    res = client.put(
        f"/api/v1/customers/{plain['id']}/pos-profile",
        headers=actors["cashier_headers"],
        json={
            "branch_id": actors["second_branch_id"],
            "name": "Lucía Editada",
            "phone": "6675551101",
            "birthday": {"day": 29, "month": 2},
            "marketing_opt_in": True,
            "privacy_notice_accepted": True,
        },
    )
    assert res.status_code == 200, res.text
    updated = res.json()
    assert updated["name"] == "Lucía Editada"
    assert updated["birthday_day"] == 29
    assert updated["birthday_month"] == 2
    assert updated["birthday_year"] is None
    assert updated["marketing_opt_in"] is True
    assert updated["marketing_opt_in_at"] is not None
    assert updated["privacy_notice_accepted_at"] is not None
    assert any(p["normalized_number"] == "+526675551101" for p in updated["phones"])

    # Mobile customer with identity: cashier cannot change phone without customers.manage
    reg = register(client, phone="6697778899")
    assert reg.status_code == 200, reg.text
    prof = client.put(
        BASE + "/profile",
        headers=HEADERS,
        json={"name": "Cliente Móvil", "birthday_day": 14, "birthday_month": 7},
    )
    assert prof.status_code == 200, prof.text
    cid = prof.json()["id"]

    # Non-phone update from cashier succeeds
    non_phone = client.put(
        f"/api/v1/customers/{cid}/pos-profile",
        headers=actors["cashier_headers"],
        json={
            "branch_id": actors["second_branch_id"],
            "name": "Cliente Móvil Editado",
            "marketing_opt_in": True,
            "privacy_notice_accepted": True,
        },
    )
    assert non_phone.status_code == 200, non_phone.text

    # Phone change by cashier fails 403
    cashier_phone_change = client.put(
        f"/api/v1/customers/{cid}/pos-profile",
        headers=actors["cashier_headers"],
        json={
            "branch_id": actors["second_branch_id"],
            "name": "Cliente Móvil Editado",
            "phone": "6697778800",
        },
    )
    assert cashier_phone_change.status_code == 403, cashier_phone_change.text

    # Phone change by manager/admin with customers.manage succeeds
    admin_phone_change = client.put(
        f"/api/v1/customers/{cid}/pos-profile",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "name": "Cliente Móvil Admin",
            "phone": "6697778800",
        },
    )
    assert admin_phone_change.status_code == 200, admin_phone_change.text
    assert any(
        p["normalized_number"] == "+526697778800" for p in admin_phone_change.json()["phones"]
    )

    # Attempting to clear phone on a customer with active mobile identity is blocked (409)
    clear_mobile_phone = client.put(
        f"/api/v1/customers/{cid}/pos-profile",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "name": "Cliente Móvil Admin",
            "phone": "",
        },
    )
    assert clear_mobile_phone.status_code == 409, clear_mobile_phone.text
    assert clear_mobile_phone.json()["detail"]["code"] == "customer_phone_required"


# ---------------------------------------------------------------------------
# TDD-TC-519: Agile addresses & one-off delivery address override
# ---------------------------------------------------------------------------


def test_tdd_tc_519_agile_address_and_one_off_delivery_override() -> None:
    client = _client_with_seeded_database()
    actors = _seed_second_branch_and_actors(client)
    assert _open_shift(client, 10000).status_code == 200

    customer = _make_customer_with_phone(
        client, name="Cliente Domicilio", phone="6674445566"
    ).json()

    # Cross-branch agile address requires only alias, street, exterior_number, neighborhood
    addr_resp = client.post(
        f"/api/v1/customers/{customer['id']}/addresses",
        headers=_admin_headers(),
        json={
            "branch_id": actors["second_branch_id"],
            "alias": "Oficina",
            "street": "Av. Álvaro Obregón",
            "exterior_number": "450",
            "neighborhood": "Centro",
        },
    )
    assert addr_resp.status_code == 200, addr_resp.text
    addr = addr_resp.json()
    assert addr["alias"] == "Oficina"
    assert addr["city"] == "Culiacán"
    assert addr["state"] == "Sinaloa"

    # Reject passing both delivery_address_id and delivery_address_override
    conflict = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "delivery",
            "payment_method_intent": "cash",
            "customer_id": customer["id"],
            "delivery_address_id": addr["id"],
            "delivery_address_override": {
                "alias": "Otro",
                "street": "Blvd. Pedro Infante",
                "exterior_number": "100",
                "neighborhood": "Desarrollo Urbano",
            },
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert conflict.status_code == 422, conflict.text
    assert conflict.json()["detail"]["code"] == "delivery_address_conflict"

    # Reject one-off override on non-delivery orders
    wrong_mode = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": customer["id"],
            "delivery_address_override": {
                "street": "Blvd. Pedro Infante",
                "exterior_number": "100",
                "neighborhood": "Centro",
            },
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert wrong_mode.status_code == 422, wrong_mode.text

    # Create delivery order with one-off override -> frozen snapshot, zero DB addresses
    one_off = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "delivery",
            "payment_method_intent": "transfer",
            "customer_id": customer["id"],
            "delivery_address_override": {
                "street": "Blvd. Pedro Infante",
                "exterior_number": "2200",
                "neighborhood": "Recursos Hidráulicos",
                "references": "Portón negro",
            },
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert one_off.status_code == 200, one_off.text
    order = one_off.json()
    assert order.get("delivery_address_id") is None
    assert order["delivery_address_snapshot"]["id"] is None
    assert order["delivery_address_snapshot"]["one_off"] is True
    assert order["delivery_address_snapshot"]["street"] == "Blvd. Pedro Infante"
    assert order["delivery_address_snapshot"]["exterior_number"] == "2200"

    with _test_session_factory(client)() as session:
        addr_count = session.scalar(
            sa.select(sa.func.count())
            .select_from(models.customer_addresses)
            .where(models.customer_addresses.c.customer_id == customer["id"])
        )
        assert addr_count == 1  # Only the earlier saved "Oficina" address

    for bad_coords in (
        {"latitude": "invalid", "longitude": "-107.39"},
        {"latitude": 95, "longitude": -107.39},
        {"latitude": 24.8},
    ):
        bad_coord_resp = client.post(
            "/api/v1/orders",
            headers=_admin_headers(),
            json={
                "branch_id": BRANCH_ID,
                "register_id": "CAJA-01",
                "order_type": "delivery",
                "payment_method_intent": "transfer",
                "customer_id": customer["id"],
                "delivery_address_override": {
                    "street": "Blvd. Pedro Infante",
                    "exterior_number": "2200",
                    "neighborhood": "Recursos Hidráulicos",
                    **bad_coords,
                },
                "lines": [{"product_id": BURGER_ID, "quantity": 1}],
            },
        )
        assert bad_coord_resp.status_code == 422, bad_coord_resp.text
        assert bad_coord_resp.json()["detail"]["code"] == "invalid_customer_address"


# ---------------------------------------------------------------------------
# TDD-TC-520: Delivery cash tender/change vs takeout no-payment-intent
# ---------------------------------------------------------------------------


def test_tdd_tc_520_delivery_cash_tender_and_takeout_no_payment_intent() -> None:
    client = _client_with_seeded_database()
    assert _open_shift(client, 10000).status_code == 200
    customer = _make_customer_with_phone(client, name="Cliente Cambio", phone="6673334455").json()

    # Valid delivery + cash + tender >= total
    good = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "delivery",
            "payment_method_intent": "cash",
            "delivery_cash_tender": "500.00",
            "customer_id": customer["id"],
            "delivery_address_override": {
                "street": "Av. Insurgentes",
                "exterior_number": "12",
                "neighborhood": "Centro",
            },
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert good.status_code == 200, good.text
    data = good.json()
    assert data["delivery_cash_tender_cents"] == 50000
    assert data["delivery_change_cents"] == 50000 - data["total_cents"]

    detail = client.get(f"/api/v1/orders/{data['id']}", headers=_admin_headers()).json()
    assert detail["delivery_cash_tender_cents"] == 50000
    assert detail["delivery_change_cents"] == 50000 - data["total_cents"]

    # Reject >2 decimal places, insufficient tender, non-cash, and takeout tender
    bad_cases = [
        {
            "order_type": "delivery",
            "payment_method_intent": "cash",
            "delivery_cash_tender": "500.123",
        },
        {
            "order_type": "delivery",
            "payment_method_intent": "cash",
            "delivery_cash_tender": "50.00",
        },
        {
            "order_type": "delivery",
            "payment_method_intent": "debit_card",
            "delivery_cash_tender": "500.00",
        },
        {"order_type": "takeout", "delivery_cash_tender": "500.00"},
    ]
    for extra in bad_cases:
        resp = client.post(
            "/api/v1/orders",
            headers=_admin_headers(),
            json={
                "branch_id": BRANCH_ID,
                "register_id": "CAJA-01",
                "customer_id": customer["id"],
                **(
                    {
                        "delivery_address_override": {
                            "street": "Av. Insurgentes",
                            "exterior_number": "12",
                            "neighborhood": "Centro",
                        }
                    }
                    if extra["order_type"] == "delivery"
                    else {}
                ),
                **extra,
                "lines": [{"product_id": BURGER_ID, "quantity": 1}],
            },
        )
        assert resp.status_code == 422, (
            f"Expected 422 for {extra}, got {resp.status_code}: {resp.text}"
        )
        assert resp.json()["detail"]["code"] == "delivery_cash_tender_invalid"

    # Takeout order without payment_method_intent succeeds cleanly
    takeout = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": customer["id"],
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert takeout.status_code == 200, takeout.text
    assert takeout.json()["payment_method_intent"] is None
    assert takeout.json()["delivery_cash_tender_cents"] is None


# ---------------------------------------------------------------------------
# TDD-TC-521: Estimated pickup time & scheduled order phone reuse
# ---------------------------------------------------------------------------


def test_tdd_tc_521_estimated_pickup_time_and_scheduled_phone_reuse() -> None:
    client = _client_with_seeded_database()
    assert _open_shift(client, 10000).status_code == 200
    with _test_session_factory(client)() as session:
        upsert_branch_operating_hours(
            session,
            organization_id=ORGANIZATION_ID,
            branch_id=BRANCH_ID,
            hours=default_branch_operating_hours(),
            now=datetime.now(timezone.utc),
        )
        session.commit()

    customer = _make_customer_with_phone(client, name="Roberto Pick", phone="6678889900").json()

    # Immediate takeout with HH:MM pickup time succeeds
    ok = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": customer["id"],
            "estimated_pickup_time": "14:30",
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["estimated_pickup_time"] == "14:30"
    detail = client.get(f"/api/v1/orders/{ok.json()['id']}", headers=_admin_headers()).json()
    assert detail["estimated_pickup_time"] == "14:30"

    # Reject malformed HH:MM or non-takeout or scheduled takeout
    scheduled_dt = _next_open_weekday_10am()
    for bad_body in (
        {"order_type": "takeout", "estimated_pickup_time": "25:99"},
        {"order_type": "takeout", "estimated_pickup_time": "9:30"},
        {"order_type": "dine-in", "estimated_pickup_time": "14:30"},
        {
            "order_type": "delivery",
            "payment_method_intent": "cash",
            "delivery_address_override": {
                "street": "Calle 1",
                "exterior_number": "1",
                "neighborhood": "Col",
            },
            "estimated_pickup_time": "14:30",
        },
        {
            "order_type": "takeout",
            "scheduled_for": scheduled_dt.isoformat(),
            "estimated_pickup_time": "10:00",
        },
    ):
        resp = client.post(
            "/api/v1/orders",
            headers=_admin_headers(),
            json={
                "branch_id": BRANCH_ID,
                "register_id": "CAJA-01",
                "customer_id": customer["id"],
                "lines": [{"product_id": BURGER_ID, "quantity": 1}],
                **bad_body,
            },
        )
        assert resp.status_code == 422, (
            f"Expected 422 for {bad_body}, got {resp.status_code}: {resp.text}"
        )
        assert resp.json()["detail"]["code"] == "invalid_estimated_pickup_time"

    # Scheduled order with customer_id and omitted customer_phone reuses customer's primary phone
    sched = client.post(
        "/api/v1/orders",
        headers={**_admin_headers(), "Idempotency-Key": str(uuid.uuid4())},
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": customer["id"],
            "scheduled_for": scheduled_dt.isoformat(),
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert sched.status_code == 200, sched.text
    assert sched.json()["status"] == "SCHEDULED"
    assert sched.json()["customer_phone"] == "+526678889900"


# ---------------------------------------------------------------------------
# TDD-TC-522: Inventory invariants across delivery, takeout, dine-in & scheduled
# ---------------------------------------------------------------------------


def test_tdd_tc_522_inventory_invariants_across_all_three_modalities() -> None:
    client = _client_with_seeded_database()
    assert _open_shift(client, 10000).status_code == 200
    with _test_session_factory(client)() as session:
        upsert_branch_operating_hours(
            session,
            organization_id=ORGANIZATION_ID,
            branch_id=BRANCH_ID,
            hours=default_branch_operating_hours(),
            now=datetime.now(timezone.utc),
        )
        session.commit()

    stock_before = client.get("/api/v1/inventory/stock", headers=_admin_headers()).json()
    beef = next(i for i in stock_before if i["sku"] == "INV-BEEF")
    initial_beef = beef["quantity_on_hand"]

    customer = _make_customer_with_phone(client, name="Inv Cliente", phone="6677770011").json()

    # 1. Draft preview (/orders/quote, like client-side held drafts) -> zero inventory effect
    quote_preview = client.post(
        "/api/v1/orders/quote",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "order_type": "dine-in",
            "customer_id": customer["id"],
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert quote_preview.status_code == 200, quote_preview.text

    # 2. Scheduled order -> zero inventory effect
    sched = client.post(
        "/api/v1/orders",
        headers={**_admin_headers(), "Idempotency-Key": str(uuid.uuid4())},
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": customer["id"],
            "scheduled_for": _next_open_weekday_10am().isoformat(),
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert sched.status_code == 200, sched.text
    stock_mid = next(
        i
        for i in client.get("/api/v1/inventory/stock", headers=_admin_headers()).json()
        if i["id"] == beef["id"]
    )["quantity_on_hand"]
    assert stock_mid == initial_beef

    # 3. Immediate confirmation on delivery, takeout, dine-in all reserve 120g beef immediately
    order_ids: dict[str, str] = {}
    for mode in ("delivery", "takeout", "dine-in"):
        body: dict[str, Any] = {
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": mode,
            "customer_id": customer["id"] if mode != "dine-in" else None,
            "owner_name": "Cliente Mesa" if mode == "dine-in" else None,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        }
        if mode == "delivery":
            body["payment_method_intent"] = "cash"
            body["delivery_address_override"] = {
                "street": "Calle Inv",
                "exterior_number": "1",
                "neighborhood": "Centro",
            }
        created = client.post("/api/v1/orders", headers=_admin_headers(), json=body)
        assert created.status_code == 200, f"{mode}: {created.text}"
        order_ids[mode] = created.json()["id"]

    stock_after_3 = next(
        i
        for i in client.get("/api/v1/inventory/stock", headers=_admin_headers()).json()
        if i["id"] == beef["id"]
    )["quantity_on_hand"]
    assert stock_after_3 == initial_beef - 360

    # Cancel takeout BEFORE preparation -> RESERVATION_RELEASE (+120)
    c_before = client.post(
        f"/api/v1/orders/{order_ids['takeout']}/cancel",
        headers=_admin_headers(),
        json={"reason": "Cliente cambió de opinión"},
    )
    assert c_before.status_code == 200, c_before.text
    stock_after_release = next(
        i
        for i in client.get("/api/v1/inventory/stock", headers=_admin_headers()).json()
        if i["id"] == beef["id"]
    )["quantity_on_hand"]
    assert stock_after_release == initial_beef - 240

    # Complete KDS tasks on delivery, then cancel with waste -> stock stays reduced & WASTE recorded
    delivery_detail = client.get(
        f"/api/v1/orders/{order_ids['delivery']}", headers=_admin_headers()
    ).json()
    for task in delivery_detail["production_tasks"]:
        assert (
            client.post(
                f"/api/v1/kds/tasks/{task['id']}/transition",
                headers=_admin_headers(),
                json={"status": "IN_PROGRESS"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/kds/tasks/{task['id']}/transition",
                headers=_admin_headers(),
                json={"status": "COMPLETED"},
            ).status_code
            == 200
        )
    c_after = client.post(
        f"/api/v1/orders/{order_ids['delivery']}/cancel",
        headers=_admin_headers(),
        json={"reason": "No contestó al repartidor", "classification": "waste"},
    )
    assert c_after.status_code == 200, c_after.text
    kardex = client.get(
        f"/api/v1/inventory/kardex?item_id={beef['id']}", headers=_admin_headers()
    ).json()
    assert any(m["movement_type"] == "WASTE" for m in kardex)
    with _test_session_factory(client)() as session:
        waste_row = session.scalar(
            sa.select(models.inventory_movements.c.id)
            .where(
                models.inventory_movements.c.source_id == order_ids["delivery"],
                models.inventory_movements.c.movement_type == "WASTE",
            )
            .limit(1)
        )
        assert waste_row is not None


# ---------------------------------------------------------------------------
# TDD-TC-523: Birthday policy, exact math, annual cap, reversal, delete/merge
# ---------------------------------------------------------------------------


def test_tdd_tc_523_birthday_courtesy_policy_redemption_reversal_and_admin_history() -> None:
    from restaurant_os.birthday_courtesy import is_birthday_in_window

    # Pure window helper boundaries: leap day + Dec/Jan year wrap
    assert is_birthday_in_window(29, 2, date(2025, 2, 28), "day") is True
    assert is_birthday_in_window(29, 2, date(2025, 3, 1), "day") is False
    assert is_birthday_in_window(31, 12, date(2027, 1, 2), "week") is True
    assert is_birthday_in_window(2, 1, date(2026, 12, 31), "week") is True
    assert is_birthday_in_window(15, 3, date(2026, 3, 1), "month") is True

    client = _client_with_seeded_database()
    actors = _seed_second_branch_and_actors(client)
    assert _open_shift(client, 10000).status_code == 200

    # Unauthorized cashier cannot update birthday policy
    unauth = client.put(
        "/api/v1/customers/birthday-policy",
        headers=actors["cashier_headers"],
        json={
            "enabled": True,
            "window_mode": "day",
            "benefit_type": "percent",
            "benefit_value": "15.00",
        },
    )
    assert unauth.status_code == 403, unauth.text

    # Reject >2 decimal places on benefit_value
    bad_dec = client.put(
        "/api/v1/customers/birthday-policy",
        headers=_admin_headers(),
        json={
            "enabled": True,
            "window_mode": "day",
            "benefit_type": "percent",
            "benefit_value": "15.125",
        },
    )
    assert bad_dec.status_code == 422, bad_dec.text

    # Set policy: 15% discount in day window
    pol = client.put(
        "/api/v1/customers/birthday-policy",
        headers=_admin_headers(),
        json={
            "enabled": True,
            "window_mode": "day",
            "benefit_type": "percent",
            "benefit_value": "15.00",
            "benefit_description": "15% por cumpleaños",
            "requires_supervisor": False,
        },
    )
    assert pol.status_code == 200, pol.text
    assert pol.json()["benefit_value"] == "15.00"

    today_local = datetime.now(ZoneInfo("America/Mazatlan")).date()
    cust = _make_customer_with_phone(
        client,
        name="Cumpleañero Hoy",
        phone="6671112233",
        birthday={"day": today_local.day, "month": today_local.month},
        marketing_opt_in=True,
    ).json()

    status_before = client.get(
        f"/api/v1/customers/{cust['id']}/birthday-status",
        params={"branch_id": BRANCH_ID},
        headers=_admin_headers(),
    )
    assert status_before.status_code == 200, status_before.text
    assert status_before.json()["eligible"] is True

    # Quote with birthday courtesy: 15% of 9500 = 1425 -> total 8075
    quote = client.post(
        "/api/v1/orders/quote",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "order_type": "takeout",
            "customer_id": cust["id"],
            "apply_birthday_courtesy": True,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert quote.status_code == 200, quote.text
    assert quote.json()["birthday_discount_cents"] == 1425
    assert quote.json()["total_cents"] == 8075

    # Cannot combine birthday courtesy with manual supervisor adjustment
    sup_auth = client.post(
        "/api/v1/orders/adjustments/authorize",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "supervisor_pin": "superadmin-test-password",
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
            "adjustment": {
                "type": "percent",
                "value": "10",
                "reason": "Manual extra",
            },
        },
    )
    assert sup_auth.status_code == 200, sup_auth.text
    stacked = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": cust["id"],
            "apply_birthday_courtesy": True,
            "adjustment_authorization_id": sup_auth.json()["authorization_id"],
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert stacked.status_code == 409, stacked.text
    assert stacked.json()["detail"]["code"] == "birthday_courtesy_adjustment_conflict"

    # Redeem courtesy on first order
    first_order = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": cust["id"],
            "apply_birthday_courtesy": True,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert first_order.status_code == 200, first_order.text
    ord_json = first_order.json()
    assert ord_json["birthday_courtesy_applied"] is True
    assert ord_json["birthday_discount_cents"] == 1425
    assert ord_json["total_cents"] == 8075

    # Second attempt in the same year is rejected 409
    second_order = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": cust["id"],
            "apply_birthday_courtesy": True,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert second_order.status_code == 409, second_order.text
    assert second_order.json()["detail"]["code"] == "birthday_courtesy_already_redeemed"

    # Cancel first order -> redemption turns REVERSED and eligibility returns
    cancel_resp = client.post(
        f"/api/v1/orders/{ord_json['id']}/cancel",
        headers=_admin_headers(),
        json={"reason": "Cliente canceló pedido"},
    )
    assert cancel_resp.status_code == 200, cancel_resp.text

    status_after_cancel = client.get(
        f"/api/v1/customers/{cust['id']}/birthday-status",
        params={"branch_id": BRANCH_ID},
        headers=_admin_headers(),
    ).json()
    assert status_after_cancel["eligible"] is True

    # Test product benefit mode: fails 422 when configured product missing, succeeds when present
    prod_pol = client.put(
        "/api/v1/customers/birthday-policy",
        headers=_admin_headers(),
        json={
            "enabled": True,
            "window_mode": "day",
            "benefit_type": "product",
            "benefit_value": "1.00",
            "benefit_product_id": SODA_ID,
            "benefit_description": "Refresco gratis",
        },
    )
    assert prod_pol.status_code == 200, prod_pol.text
    missing_prod = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": cust["id"],
            "apply_birthday_courtesy": True,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert missing_prod.status_code == 422, missing_prod.text
    assert missing_prod.json()["detail"]["code"] == "birthday_product_not_in_cart"

    with_soda = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": cust["id"],
            "apply_birthday_courtesy": True,
            "lines": [
                {"product_id": BURGER_ID, "quantity": 1},
                {"product_id": SODA_ID, "quantity": 1},
            ],
        },
    )
    assert with_soda.status_code == 200, with_soda.text
    assert with_soda.json()["birthday_discount_cents"] == 3000  # 1 seeded soda unit

    # delete_customer blocks deletion when birthday redemption history exists
    with _test_session_factory(client)() as session:
        with pytest.raises(BusinessError) as exc:
            delete_customer(session, cust["id"], BRANCH_ID, "018f6f73-2d0a-74f0-8f1c-000000000006")
        assert exc.value.code == "customer_has_history"

    # merge_customers handles duplicate REDEEMED rows cleanly without partial unique conflict
    other = _make_customer_with_phone(
        client,
        name="Segundo Perfil",
        phone="6671112299",
        birthday={"day": today_local.day, "month": today_local.month},
    ).json()
    switched_off_product = client.put(
        "/api/v1/customers/birthday-policy",
        headers=_admin_headers(),
        json={
            "enabled": True,
            "window_mode": "day",
            "benefit_type": "courtesy",
            "benefit_value": "100.00",
            "benefit_product_id": SODA_ID,
        },
    )
    assert switched_off_product.status_code == 200, switched_off_product.text
    assert switched_off_product.json()["benefit_product_id"] is None
    other_ord = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": other["id"],
            "apply_birthday_courtesy": True,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    )
    assert other_ord.status_code == 200, other_ord.text
    assert other_ord.json()["total_cents"] == 0

    with _test_session_factory(client)() as session:
        merged = merge_customers(
            session,
            cust["id"],
            [other["id"]],
            BRANCH_ID,
            "018f6f73-2d0a-74f0-8f1c-000000000006",
            dry_run=False,
        )
        assert merged["dry_run"] is False
        assert merged["target_id"] == cust["id"]
        active_redemptions = session.scalar(
            sa.select(sa.func.count())
            .select_from(models.customer_birthday_redemptions)
            .where(
                models.customer_birthday_redemptions.c.customer_id == cust["id"],
                models.customer_birthday_redemptions.c.redemption_year == today_local.year,
                models.customer_birthday_redemptions.c.status == "REDEEMED",
            )
        )
        assert active_redemptions == 1


# ---------------------------------------------------------------------------
# TDD-TC-524: Monthly birthdays report JSON/CSV + formula injection safety
# ---------------------------------------------------------------------------


def test_tdd_tc_524_birthdays_monthly_report_csv_formula_safety_and_rbac() -> None:
    client = _client_with_seeded_database()
    actors = _seed_second_branch_and_actors(client)

    assert (
        _make_customer_with_phone(
            client,
            name="=CMD('calc')",
            phone="6671000001",
            birthday={"day": 5, "month": 12},
            marketing_opt_in=True,
        ).status_code
        == 200
    )
    assert (
        _make_customer_with_phone(
            client,
            name="María Sin Promo",
            phone="6671000002",
            birthday={"day": 18, "month": 12},
            marketing_opt_in=False,
        ).status_code
        == 200
    )

    # Cashier lacks reporting/admin customer permissions -> 403
    denied = client.get(
        "/api/v1/customers/birthdays",
        params={"month": 12, "branch_id": actors["second_branch_id"]},
        headers=actors["cashier_headers"],
    )
    assert denied.status_code == 403, denied.text

    # Admin JSON report filtered by marketing_opt_in=true returns only opted-in birthday customers
    json_rep = client.get(
        "/api/v1/customers/birthdays",
        params={"month": 12, "marketing_opt_in": "true"},
        headers=_admin_headers(),
    )
    assert json_rep.status_code == 200, json_rep.text
    items = json_rep.json()["items"]
    assert len(items) == 1
    assert items[0]["name"] == "=CMD('calc')"
    assert items[0]["phone"] == "6671000001"
    assert items[0]["marketing_opt_in"] is True

    # CSV neutralizes spreadsheet formula prefixes
    csv_rep = client.get(
        "/api/v1/customers/birthdays",
        params={"month": 12, "format": "csv"},
        headers=_admin_headers(),
    )
    assert csv_rep.status_code == 200, csv_rep.text
    assert "text/csv" in csv_rep.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(csv_rep.text)))
    names = [r["nombre"] for r in rows]
    assert "'=CMD('calc')" in names


# ---------------------------------------------------------------------------
# TDD-TC-525: Customer recent orders in POS & catalog availability check
# ---------------------------------------------------------------------------


def test_tdd_tc_525_recent_orders_repeat_checks_branch_availability_and_hides_spend() -> None:
    client = _client_with_seeded_database()
    actors = _seed_second_branch_and_actors(client)
    assert _open_shift(client, 10000).status_code == 200

    cust = _make_customer_with_phone(client, name="Cliente Repetir", phone="6679991122").json()

    created = client.post(
        "/api/v1/orders",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "register_id": "CAJA-01",
            "order_type": "takeout",
            "customer_id": cust["id"],
            "lines": [
                {"product_id": BURGER_ID, "quantity": 1},
                {"product_id": FRIES_ID, "quantity": 2},
            ],
        },
    )
    assert created.status_code == 200, created.text

    # Mark FRIES unavailable in SECOND_BRANCH_ID via branch availability
    with _test_session_factory(client)() as session:
        session.execute(
            models.branch_product_availability.insert().values(
                product_id=FRIES_ID,
                branch_id=actors["second_branch_id"],
                is_available=False,
                updated_at=datetime.now(timezone.utc),
            )
        )
        session.commit()

    recent = client.get(
        f"/api/v1/customers/{cust['id']}/recent-orders",
        params={"branch_id": actors["second_branch_id"], "limit": 5},
        headers=actors["cashier_headers"],
    )
    assert recent.status_code == 200, recent.text
    payload = recent.json()
    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert "total_cents" not in item
    assert "total_spent_cents" not in payload
    by_product = {line["product_id"]: line for line in item["lines"]}
    assert by_product[BURGER_ID]["available_in_branch"] is True
    assert by_product[BURGER_ID]["current_unit_price_cents"] == 9500
    assert by_product[FRIES_ID]["available_in_branch"] is False


# ---------------------------------------------------------------------------
# TDD-TC-526 (SQLite): Offline birthday courtesy block & 0113 downgrade guard
# ---------------------------------------------------------------------------


def test_tdd_tc_526_offline_birthday_block_and_migration_downgrade_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from restaurant_os import offline_orders, operations

    client = _client_with_seeded_database()
    assert _open_shift(client, 10000).status_code == 200
    customer = _make_customer_with_phone(client, name="Cliente Offline", phone="6671230099").json()
    command_stub = {
        "command_id": str(uuid.uuid4()),
        "organization_id": ORGANIZATION_ID,
        "branch_id": BRANCH_ID,
        "device_id": "dev-01",
        "actor_id": "018f6f73-2d0a-74f0-8f1c-000000000006",
        "bundle_id": "bundle-01",
        "lease_epoch": 1,
        "aggregate_id": str(uuid.uuid4()),
        "sequence": 1,
        "idempotency_key": "offline-bday-block-001",
        "command_type": "create",
        "payload": {
            "order_type": "takeout",
            "register_id": "CAJA-01",
            "customer_id": customer["id"],
            "estimated_pickup_time": "13:15",
            "apply_birthday_courtesy": True,
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    }
    with _test_session_factory(client)() as session:
        with pytest.raises(BusinessError) as exc:
            offline_orders._execute_canonical_operation(session, command_stub, operations)
        assert exc.value.code == "birthday_courtesy_requires_online"

    # Offline delivery_address_override + delivery_cash_tender_cents are allowed cleanly
    delivery_cmd = {
        "command_id": str(uuid.uuid4()),
        "organization_id": ORGANIZATION_ID,
        "branch_id": BRANCH_ID,
        "device_id": "dev-01",
        "actor_id": "018f6f73-2d0a-74f0-8f1c-000000000006",
        "bundle_id": "bundle-01",
        "lease_epoch": 1,
        "aggregate_id": str(uuid.uuid4()),
        "sequence": 2,
        "idempotency_key": "offline-delivery-tender-001",
        "command_type": "create",
        "payload": {
            "order_type": "delivery",
            "register_id": "CAJA-01",
            "customer_id": customer["id"],
            "payment_method_intent": "cash",
            "delivery_cash_tender_cents": 20000,
            "delivery_address_override": {
                "street": "Av. Offline",
                "exterior_number": "10",
                "neighborhood": "Centro",
            },
            "lines": [{"product_id": BURGER_ID, "quantity": 1}],
        },
    }
    with _test_session_factory(client)() as session:
        offline_ord = offline_orders._execute_canonical_operation(session, delivery_cmd, operations)
        assert offline_ord["delivery_cash_tender_cents"] == 20000
        assert offline_ord["delivery_address_snapshot"]["one_off"] is True

    # Migration 0113 downgrade blocks when customer_birthday_redemptions has history
    db_file = tmp_path / "alembic_0113_guard.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    get_settings.cache_clear()
    try:
        alembic_dir = Path(__file__).resolve().parents[1] / "alembic"
        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        cfg.set_main_option("script_location", str(alembic_dir))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")
        command.upgrade(cfg, "0113_pos_order_crm_flow")

        engine = sa.create_engine(f"sqlite:///{db_file}", poolclass=StaticPool)
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            for table, values in (
                (
                    models.organizations,
                    {
                        "id": "org-1",
                        "name": "Org",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.legal_entities,
                    {
                        "id": "le-1",
                        "organization_id": "org-1",
                        "name": "LE",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.business_units,
                    {
                        "id": "bu-1",
                        "organization_id": "org-1",
                        "legal_entity_id": "le-1",
                        "name": "BU",
                        "code": "BU1",
                        "unit_type": "restaurant",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.branches,
                    {
                        "id": "br-1",
                        "organization_id": "org-1",
                        "legal_entity_id": "le-1",
                        "business_unit_id": "bu-1",
                        "name": "BR",
                        "code": "BR1",
                        "timezone": "America/Mazatlan",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.users,
                    {
                        "id": "u-1",
                        "organization_id": "org-1",
                        "email": "u@kiwi.test",
                        "display_name": "U",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.customers,
                    {
                        "id": "c-1",
                        "organization_id": "org-1",
                        "origin_branch_id": "br-1",
                        "name": "C",
                        "status": "active",
                        "created_at": now,
                        "updated_at": now,
                    },
                ),
                (
                    models.orders,
                    {
                        "id": "o-1",
                        "organization_id": "org-1",
                        "branch_id": "br-1",
                        "customer_id": "c-1",
                        "folio": "F-1",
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
                        "id": "r-1",
                        "organization_id": "org-1",
                        "branch_id": "br-1",
                        "customer_id": "c-1",
                        "order_id": "o-1",
                        "redemption_year": 2026,
                        "status": "REDEEMED",
                        "discount_cents": 500,
                        "policy_snapshot": {"benefit_type": "percent"},
                        "redeemed_by_user_id": "u-1",
                        "redeemed_at": now,
                    },
                ),
            ):
                conn.execute(table.insert().values(**values))
        engine.dispose()

        with pytest.raises(RuntimeError, match="birthday redemption history"):
            command.downgrade(cfg, "0112_cash_cut_retained_fund")
    finally:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        get_settings.cache_clear()
