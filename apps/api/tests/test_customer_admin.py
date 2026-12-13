# SEC001-SYNTHETIC-FIXTURE provenance=restaurantos-customer-admin-tests-v1
# Password literals are synthetic fixtures scoped to the local test database.
"""TDD-TC-509 / TDD-TC-510: administrator customer management (reset, delete, merge, phone 10d)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast
from uuid import uuid4

import sqlalchemy as sa
from restaurant_os import models
from restaurant_os.auth import create_session_token
from restaurant_os.config import get_settings
from restaurant_os.operations import ORGANIZATION_ID
from test_mobile_customer_password import register
from test_mobile_customer_profile import BASE, HEADERS, PROFILE, client_with_mobile
from test_platform_api import (
    BRANCH_ID,
    _admin_headers,
    _test_session_factory,
)

PHONE = "6691234567"
NEW_PASSWORD = "531698"
PRODUCT_ID = "018f6f73-2d0a-74f0-8f1c-000000000111"


def _customer(
    client: Any,
    name: str,
    phone: str | None = PHONE,
    branch_id: str | None = BRANCH_ID,
    **extra: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {"name": name, "phones": []}
    if branch_id is not None:
        body["branch_id"] = branch_id
    if phone:
        body["phones"] = [{"number": phone, "is_primary": True}]
    response = client.post("/api/v1/customers", headers=_admin_headers(), json={**body, **extra})
    assert response.status_code == 200, response.text
    if branch_id is None:
        with _test_session_factory(client)() as session:
            session.execute(
                sa.update(models.customers)
                .where(models.customers.c.id == response.json()["id"])
                .values(origin_branch_id=None)
            )
            session.commit()
    return cast(dict[str, Any], response.json())


def _reset(
    client: Any,
    customer_id: str,
    password: str = NEW_PASSWORD,
    last4: str = "4567",
    headers: dict[str, str] | None = None,
    branch_id: str | None = BRANCH_ID,
) -> Any:
    payload: dict[str, Any] = {"password": password, "confirm_phone_last4": last4}
    if branch_id is not None:
        payload["branch_id"] = branch_id
    return client.post(
        f"/api/v1/customers/{customer_id}/mobile-password",
        headers=headers or _admin_headers(),
        json=payload,
    )


def _open_shift(client: Any, key: str) -> None:
    response = client.post(
        "/api/v1/cash-shifts/open",
        headers={**_admin_headers(), "Idempotency-Key": f"{key}-shift"},
        json={"branch_id": BRANCH_ID, "register_id": "CAJA-01", "opening_cash_cents": 50000},
    )
    assert response.status_code in {200, 409}, response.text


def _order_for(
    client: Any,
    customer_id: str,
    key: str,
    *,
    cancel: bool = False,
    delivery_address_id: str | None = None,
    driver_id: str | None = None,
) -> dict[str, Any]:
    _open_shift(client, key)
    body: dict[str, Any] = {
        "branch_id": BRANCH_ID,
        "order_type": "delivery" if delivery_address_id else "takeout",
        "customer_id": customer_id,
        "lines": [{"product_id": PRODUCT_ID, "quantity": 1}],
    }
    if delivery_address_id:
        body["delivery_address_id"] = delivery_address_id
        body["payment_method_intent"] = "cash"
    if driver_id:
        body["driver_id"] = driver_id
    response = client.post(
        "/api/v1/orders",
        headers={**_admin_headers(), "Idempotency-Key": key},
        json=body,
    )
    assert response.status_code == 200, response.text
    order = cast(dict[str, Any], response.json())
    if cancel:
        cancelled = client.post(
            f"/api/v1/orders/{order['id']}/cancel",
            headers={**_admin_headers(), "Idempotency-Key": f"{key}-cancel"},
            json={"reason": "Prueba historial cancelado"},
        )
        assert cancelled.status_code == 200, cancelled.text
    return order


def _second_branch(client: Any) -> str:
    branch_id = str(uuid4())
    now = datetime.now(UTC)
    with _test_session_factory(client)() as session:
        session.execute(
            models.branches.insert().values(
                id=branch_id,
                organization_id=ORGANIZATION_ID,
                legal_entity_id="018f6f73-2d0a-74f0-8f1c-000000000002",
                business_unit_id="018f6f73-2d0a-74f0-8f1c-000000000015",
                name="Sucursal Norte",
                code=f"NRT{branch_id[:4].upper()}",
                timezone="America/Mazatlan",
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    return branch_id


def _headers_for_role(
    client: Any,
    permission: str | None,
    *,
    scope: str = "branch",
    branch_id: str | None = BRANCH_ID,
) -> dict[str, str]:
    user_id, role_id, now = str(uuid4()), str(uuid4()), datetime.now(UTC)
    with _test_session_factory(client)() as session:
        session.execute(
            models.roles.insert().values(
                id=role_id,
                organization_id=ORGANIZATION_ID,
                name=f"Rol {role_id[:6]}",
                scope=scope,
                created_at=now,
            )
        )
        session.execute(
            models.users.insert().values(
                id=user_id,
                organization_id=ORGANIZATION_ID,
                email=f"{user_id}@example.test",
                display_name="Rol de prueba",
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        if permission:
            permission_id = session.scalar(
                sa.select(models.permissions.c.id).where(models.permissions.c.code == permission)
            )
            assert permission_id is not None
            session.execute(
                models.role_permissions.insert().values(
                    role_id=role_id, permission_id=permission_id
                )
            )
        session.execute(
            models.user_roles.insert().values(
                user_id=user_id,
                role_id=role_id,
                branch_id=None if scope == "organization" else branch_id,
            )
        )
        session.commit()
    token = create_session_token({"sub": user_id}, get_settings().secret_key)
    return {"Authorization": f"Bearer {token}"}


def _add_address(client: Any, customer_id: str, alias: str = "Casa") -> dict[str, Any]:
    response = client.post(
        f"/api/v1/customers/{customer_id}/addresses",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "alias": alias,
            "street": f"Calle {alias}",
            "exterior_number": "10",
            "neighborhood": "Centro",
            "postal_code": "82000",
            "city": "Mazatlan",
            "municipality": "Mazatlan",
            "state": "Sinaloa",
            "is_default": True,
        },
    )
    assert response.status_code == 200, response.text
    return cast(dict[str, Any], response.json())


def test_tc509_permissions_scope_and_session_projection() -> None:
    client = client_with_mobile()
    branch_b = _second_branch(client)
    customer_a = _customer(client, "Cliente A", phone=PHONE)
    customer_b = _customer(client, "Cliente B", phone="6691112200", branch_id=branch_b)
    global_customer = _customer(client, "Cliente Global", phone="6691113300", branch_id=None)

    cashier = _headers_for_role(client, "orders.create")
    leader = _headers_for_role(client, "orders.cancel")
    manager_a = _headers_for_role(client, "catalog.manage", branch_id=BRANCH_ID)
    manager_org = _headers_for_role(client, "catalog.manage", scope="organization")

    # Session capabilities fail closed unless actor has customers.manage.
    assert client.get("/api/v1/auth/session", headers=_admin_headers()).json()[
        "admin_capabilities"
    ]["customers.manage"] is True
    assert client.get("/api/v1/auth/session", headers=manager_a).json()[
        "admin_capabilities"
    ]["customers.manage"] is True
    assert client.get("/api/v1/auth/session", headers=leader).json()[
        "admin_capabilities"
    ]["customers.manage"] is False
    assert client.get("/api/v1/auth/session", headers=cashier).json()[
        "admin_capabilities"
    ]["customers.manage"] is False

    # Cashier and Leader (orders.cancel) are rejected for reset, delete, and merge
    for actor in (cashier, leader):
        assert _reset(client, customer_a["id"], headers=actor).status_code == 403
        assert (
            client.delete(
                f"/api/v1/customers/{customer_a['id']}?branch_id={BRANCH_ID}", headers=actor
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/customers/{customer_a['id']}/merge",
                headers=actor,
                json={
                    "branch_id": BRANCH_ID,
                    "source_customer_ids": [customer_b["id"]],
                    "dry_run": True,
                },
            ).status_code
            == 403
        )

    # Branch manager manages branch A, NOT branch B or global (origin_branch_id=None).
    assert _reset(client, customer_a["id"], headers=manager_a).status_code == 200
    assert (
        _reset(
            client, customer_b["id"], last4="2200", headers=manager_a, branch_id=None
        ).status_code
        == 403
    )
    assert (
        _reset(
            client, global_customer["id"], last4="3300", headers=manager_a, branch_id=None
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/customers/{global_customer['id']}", headers=manager_a).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/customers/{customer_a['id']}/merge",
            headers=manager_a,
            json={"source_customer_ids": [global_customer["id"]], "dry_run": True},
        ).status_code
        == 403
    )

    # Org manager & admin (organization_all_permissions) can manage global customer too
    assert (
        _reset(
            client, global_customer["id"], last4="3300", headers=manager_org, branch_id=None
        ).status_code
        == 200
    )
    assert _reset(client, customer_b["id"], last4="2200", branch_id=branch_b).status_code == 200


def test_tc509_reset_password_clears_throttle_revokes_sessions_and_preserves_spaces() -> None:
    from restaurant_os.mobile_customers import COOKIE

    client = client_with_mobile()
    customer = _customer(client, "Miguel")
    assert register(client).status_code == 200
    old_cookie = client.cookies.get(COOKIE)

    # Trigger 5 failed attempts on this phone to hit the 429 rate limit
    for _ in range(5):
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": PHONE, "password": "wrong1"},
        )
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": PHONE, "password": "Kw26!a"},
        ).status_code
        == 429
    )

    # Validation checks: wrong last4, invalid length (including spaces kept exact)
    assert _reset(client, customer["id"], last4="0000").status_code == 422
    assert _reset(client, customer["id"], password="12345").status_code == 422
    assert _reset(client, customer["id"], password="1234567").status_code == 422

    # 6 free characters with spaces preserved ("a b!12")
    spaced_pwd = "a b!12"
    done = _reset(client, customer["id"], password=spaced_pwd)
    assert done.status_code == 200, done.text
    assert spaced_pwd not in done.text

    # Throttle cleared & sessions revoked; old password rejected, new password works immediately
    client.cookies.clear()
    stale = client.get(BASE + "/profile", headers={"Cookie": f"{COOKIE}={old_cookie}"})
    assert stale.status_code == 401
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": PHONE, "password": "Kw26!a"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": PHONE, "password": spaced_pwd},
        ).status_code
        == 200
    )

    with _test_session_factory(client)() as session:
        events = (
            session.execute(
                sa.select(models.audit_events).where(
                    models.audit_events.c.action == "customer.mobile_password_reset"
                )
            )
            .mappings()
            .all()
        )
        assert len(events) == 1
        assert spaced_pwd not in str(events[0]["payload"])


def test_tc509_reset_creates_identity_if_phone_exists_and_blocks_inactive_or_conflict() -> None:
    client = client_with_mobile()
    # 1. Customer with phone but NO mobile identity yet -> creates & links identity
    phone_only = _customer(client, "Solo Teléfono", phone="6693334444")
    created = _reset(client, phone_only["id"], last4="4444")
    assert created.status_code == 200, created.text
    assert created.json()["identity_created"] is True
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": "6693334444", "password": NEW_PASSWORD},
        ).status_code
        == 200
    )

    # 2. Duplicate customer sharing same phone cannot overwrite first customer's linked identity
    dup = _customer(client, "Duplicado Teléfono", phone=None)
    with _test_session_factory(client)() as session:
        now = datetime.now(UTC)
        session.execute(
            models.customer_phones.insert().values(
                id=str(uuid4()),
                customer_id=dup["id"],
                captured_number="6693334444",
                normalized_number="+526693334444",
                is_primary=True,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    conflict = _reset(client, dup["id"], last4="4444")
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["detail"]["code"] == "mobile_identity_belongs_to_other_customer"

    # 3. Customer without any active phone -> 409 customer_phone_required
    no_phone = _customer(client, "Sin Teléfono", phone=None)
    missing = _reset(client, no_phone["id"], last4="0000")
    assert missing.status_code == 409, missing.text
    assert missing.json()["detail"]["code"] == "customer_phone_required"

    # 4. Inactive customer is rejected and never reactivated
    assert (
        client.put(
            f"/api/v1/customers/{phone_only['id']}",
            headers=_admin_headers(),
            json={"branch_id": BRANCH_ID, "status": "inactive"},
        ).status_code
        == 200
    )
    inactive = _reset(client, phone_only["id"], last4="4444")
    assert inactive.status_code == 409, inactive.text
    assert inactive.json()["detail"]["code"] == "customer_inactive"
    with _test_session_factory(client)() as session:
        assert (
            session.scalar(
                sa.select(models.customers.c.status).where(
                    models.customers.c.id == phone_only["id"]
                )
            )
            == "inactive"
        )


def test_tc510_delete_blocks_all_operational_history_and_preserves_unlinked_identities() -> None:
    client = client_with_mobile()

    # Create free customer with linked mobile identity + address + tax profile
    assert register(client, phone=PHONE).status_code == 200
    prof = client.put(BASE + "/profile", headers=HEADERS, json=PROFILE)
    assert prof.status_code == 200
    free_id = prof.json()["id"]
    _add_address(client, free_id, alias="Depto")
    assert (
        client.put(
            f"/api/v1/customers/{free_id}/tax-profile",
            headers=_admin_headers(),
            json={
                "branch_id": BRANCH_ID,
                "legal_name": "ANA PRUEBA",
                "tax_id": "XAXX010101000",
                "tax_regime": "612",
                "fiscal_postal_code": "82000",
            },
        ).status_code
        == 200
    )

    # Unlinked mobile identity for another phone shared by a CRM-only customer: must survive delete
    assert register(client, phone="6695556666").status_code == 200
    crm_sharing_phone = _customer(client, "Solo CRM", phone="6695556666")
    assert (
        client.delete(
            f"/api/v1/customers/{crm_sharing_phone['id']}?branch_id={BRANCH_ID}",
            headers=_admin_headers(),
        ).status_code
        == 200
    )
    with _test_session_factory(client)() as session:
        assert (
            session.scalar(
                sa.select(models.mobile_customer_identities.c.id).where(
                    models.mobile_customer_identities.c.phone == "+526695556666"
                )
            )
            is not None
        )

    # Linked identity delete removes customer, phones, addresses, tax, mobile identity.
    deleted = client.delete(
        f"/api/v1/customers/{free_id}?branch_id={BRANCH_ID}", headers=_admin_headers()
    )
    assert deleted.status_code == 200, deleted.text
    with _test_session_factory(client)() as session:
        assert (
            session.scalar(sa.select(models.customers.c.id).where(models.customers.c.id == free_id))
            is None
        )
        assert (
            session.scalar(
                sa.select(models.mobile_customer_identities.c.id).where(
                    models.mobile_customer_identities.c.phone == f"+52{PHONE}"
                )
            )
            is None
        )
        assert (
            session.scalar(
                sa.select(models.audit_events.c.id).where(
                    models.audit_events.c.action == "customer.deleted",
                    models.audit_events.c.entity_id == free_id,
                )
            )
            is not None
        )

    # Customer with CANCELLED order cannot be deleted
    cancelled_cust = _customer(client, "Cancelado", phone="6691110001")
    _order_for(client, cancelled_cust["id"], "cust-admin-cancelled", cancel=True)
    res_cancel = client.delete(
        f"/api/v1/customers/{cancelled_cust['id']}?branch_id={BRANCH_ID}",
        headers=_admin_headers(),
    )
    assert res_cancel.status_code == 409
    assert res_cancel.json()["detail"]["code"] == "customer_has_history"

    # Customer referenced only by public_order_intents cannot be deleted
    intent_cust = _customer(client, "Con Intent", phone="6691110002")
    with _test_session_factory(client)() as session:
        pub_key = session.scalar(sa.select(models.public_order_keys.c.public_key).limit(1))
        assert pub_key is not None
        session.execute(
            models.public_order_intents.insert().values(
                id=str(uuid4()),
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                public_key=pub_key,
                public_reference=f"PUB-{uuid4().hex[:8]}",
                correlation_id=str(uuid4()),
                status="PENDING_REVIEW",
                customer_snapshot={"name": "Con Intent", "phone": "6691110002"},
                customer_id=intent_cust["id"],
                order_type="takeout",
                total_cents=1000,
                currency="MXN",
                version=1,
                created_at=datetime.now(UTC),
            )
        )
        session.commit()
    res_intent = client.delete(
        f"/api/v1/customers/{intent_cust['id']}?branch_id={BRANCH_ID}",
        headers=_admin_headers(),
    )
    assert res_intent.status_code == 409
    assert res_intent.json()["detail"]["code"] == "customer_has_history"

    # Customer referenced directly by delivery_assignments cannot be deleted.
    deliv_cust = _customer(client, "Con Entrega", phone="6691110003")
    driver_res = client.post(
        "/api/v1/drivers",
        headers=_admin_headers(),
        json={
            "employee_code": "DRV999",
            "name": "Repartidor Test",
            "license_number": "LIC-999",
            "motorcycle_plate": "PLT-999",
            "branch_id": BRANCH_ID,
            "phone": "6690009999",
            "address": "Base",
            "emergency_contact_name": "Contacto",
        },
    )
    assert driver_res.status_code == 200, driver_res.text
    driver_id = driver_res.json()["id"]
    order_no_cust = _order_for(client, cancelled_cust["id"], "cust-admin-deliv-src")
    with _test_session_factory(client)() as session:
        # Detach order.customer_id and bind only delivery_assignments.customer_id
        session.execute(
            sa.update(models.orders)
            .where(models.orders.c.id == order_no_cust["id"])
            .values(customer_id=None)
        )
        session.execute(
            models.delivery_assignments.insert().values(
                id=str(uuid4()),
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                order_id=order_no_cust["id"],
                driver_id=driver_id,
                customer_id=deliv_cust["id"],
                driver_name_snapshot="Repartidor Test",
                customer_name_snapshot="Con Entrega",
                delivery_address_snapshot={"street": "Calle 1"},
                order_total_cents=order_no_cust["total_cents"],
                currency="MXN",
                line_count=1,
                item_quantity=1,
                status="ASSIGNED",
                assigned_by="018f6f73-2d0a-74f0-8f1c-000000000006",
                assigned_at=datetime.now(UTC),
            )
        )
        session.commit()
    res_deliv = client.delete(
        f"/api/v1/customers/{deliv_cust['id']}?branch_id={BRANCH_ID}",
        headers=_admin_headers(),
    )
    assert res_deliv.status_code == 409
    assert res_deliv.json()["detail"]["code"] == "customer_has_history"


def test_tc510_merge_moves_history_identities_and_atomic_birthday() -> None:
    client = client_with_mobile()
    # Target WITHOUT mobile identity, WITH partial birthday (day=21, month=5, year=None)
    target = _customer(
        client,
        "Destino Final",
        phone=PHONE,
        email="destino@example.test",
        birthday_day=21,
        birthday_month=5,
    )
    # Source 1 has mobile identity and distinct birthday with year.
    assert register(client, phone="6692220001").status_code == 200
    source1_prof = client.put(
        BASE + "/profile",
        headers=HEADERS,
        json={
            "name": "Duplicado Uno", "birthday_day": 10, "birthday_month": 8, "birthday_year": 1990,
        },
    ).json()
    source1_addr_id = _add_address(client, source1_prof["id"], alias="Oficina")["id"]
    _order_for(client, source1_prof["id"], "merge-src-order-1", delivery_address_id=source1_addr_id)

    url = f"/api/v1/customers/{target['id']}/merge"
    body = {"branch_id": BRANCH_ID, "source_customer_ids": [source1_prof["id"]]}

    preview = client.post(url, headers=_admin_headers(), json={**body, "dry_run": True})
    assert preview.status_code == 200, preview.text
    assert preview.json()["moved"]["orders"] == 1
    assert preview.json()["moved"]["mobile_identities_transferred"] == 1
    assert preview.json()["moved"]["mobile_identities_deactivated"] == 0
    with _test_session_factory(client)() as session:
        assert (
            session.scalar(
                sa.select(models.customers.c.id).where(models.customers.c.id == source1_prof["id"])
            )
            == source1_prof["id"]
        )

    done = client.post(url, headers=_admin_headers(), json=body)
    assert done.status_code == 200, done.text
    assert done.json()["moved"]["mobile_identities_transferred"] == 1
    with _test_session_factory(client)() as session:
        order = (
            session.execute(
                sa.select(models.orders).where(models.orders.c.customer_id == target["id"])
            )
            .mappings()
            .one()
        )
        assert "Duplicado Uno" in str(order["customer_snapshot"])
        assert "Oficina" in str(order["delivery_address_snapshot"])
        target_row = (
            session.execute(
                sa.select(models.customers).where(models.customers.c.id == target["id"])
            )
            .mappings()
            .one()
        )
        # Atomic birthday: target already had 21/05, so source's 1990 must NOT bleed into target!
        assert target_row["birthday_day"] == 21
        assert target_row["birthday_month"] == 5
        assert target_row["birthday_year"] is None
        assert target_row["email"] == "destino@example.test"
        # Mobile identity transferred to target
        ident = (
            session.execute(
                sa.select(models.mobile_customer_identities).where(
                    models.mobile_customer_identities.c.customer_id == target["id"]
                )
            )
            .mappings()
            .one()
        )
        assert ident["phone"] == "+526692220001"

    # Now target HAS mobile identity; merge Source 2 (which ALSO has mobile identity) -> deactivated
    client.cookies.clear()
    assert register(client, phone="6692220002").status_code == 200
    source2_prof = client.put(
        BASE + "/profile",
        headers=HEADERS,
        json={"name": "Duplicado Dos", "birthday_day": 1, "birthday_month": 2},
    ).json()
    done2 = client.post(
        url,
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "source_customer_ids": [source2_prof["id"]]},
    )
    assert done2.status_code == 200, done2.text
    assert done2.json()["moved"]["mobile_identities_deactivated"] == 1
    with _test_session_factory(client)() as session:
        assert (
            session.scalar(
                sa.select(models.mobile_customer_identities.c.id).where(
                    models.mobile_customer_identities.c.phone == "+526692220002"
                )
            )
            is None
        )
        events = (
            session.execute(
                sa.select(models.audit_events).where(
                    models.audit_events.c.action == "customer.merged"
                )
            )
            .mappings()
            .all()
        )
        assert len(events) == 2

    # Inactive target cannot receive merges
    assert (
        client.put(
            f"/api/v1/customers/{target['id']}",
            headers=_admin_headers(),
            json={"branch_id": BRANCH_ID, "status": "inactive"},
        ).status_code
        == 200
    )
    extra = _customer(client, "Extra", phone="6692220009")
    blocked_merge = client.post(
        url,
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "source_customer_ids": [extra["id"]]},
    )
    assert blocked_merge.status_code == 409
    assert blocked_merge.json()["detail"]["code"] == "customer_inactive"


def test_tc510_merge_rejects_self_and_unknown_sources() -> None:
    client = client_with_mobile()
    target = _customer(client, "Destino")
    url = f"/api/v1/customers/{target['id']}/merge"
    for sources in ([target["id"]], [str(uuid4())], []):
        response = client.post(
            url,
            headers=_admin_headers(),
            json={"branch_id": BRANCH_ID, "source_customer_ids": sources},
        )
        assert response.status_code in {404, 409, 422}, response.text


def test_tc510_phone_ten_digits_sync_search_and_directory_projections() -> None:
    from restaurant_os.customer_operational_views import CustomerOperationalPageV2
    from restaurant_os.mobile_customers import COOKIE
    from restaurant_os.operations import list_customers_page

    client = client_with_mobile()
    assert register(client, phone="+526691234567").status_code == 200
    old_cookie = client.cookies.get(COOKIE)
    prof = client.put(BASE + "/profile", headers=HEADERS, json=PROFILE).json()

    # Search by +52 formatted or plain 10 digits or dashed finds customer
    for query in ("+52 669-123-4567", "6691234567", "1234567"):
        page = client.get(
            "/api/v1/customers",
            headers=_admin_headers(),
            params={"branch_id": BRANCH_ID, "q": query, "limit": 20},
        )
        assert page.status_code == 200, page.text
        items = page.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == prof["id"]
        assert items[0]["phones"][0]["captured_number"] == PHONE
        assert items[0]["phones"][0]["normalized_number"] == f"+52{PHONE}"
        assert items[0]["mobile_access"]["has_identity"] is True
        assert items[0]["mobile_access"]["has_password"] is True
        assert items[0]["mobile_access"]["phone_last4"] == "4567"
        assert items[0]["has_operational_history"] is False

    # Admin PUT normalizes captured_number to 10 digits, syncs mobile identity,
    # and revokes previous mobile sessions
    other = _customer(client, "Otro", phone="6699998888")
    assert _reset(client, other["id"], last4="8888").status_code == 200
    collision = client.put(
        f"/api/v1/customers/{prof['id']}",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "phone": "+52 669 999 8888"},
    )
    assert collision.status_code == 409
    assert collision.json()["detail"]["code"] == "mobile_phone_in_use"

    # Cashier without customers.manage can update name but NOT linked mobile phone.
    cashier = _headers_for_role(client, "orders.create")
    assert (
        client.put(
            f"/api/v1/customers/{prof['id']}",
            headers=cashier,
            json={"branch_id": BRANCH_ID, "name": "Ana Cajero"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/customers/{prof['id']}",
            headers=cashier,
            json={"branch_id": BRANCH_ID, "phone": "6697654321"},
        ).status_code
        == 403
    )

    updated = client.put(
        f"/api/v1/customers/{prof['id']}",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "phone": "+52 669 765 4321"},
    )
    assert updated.status_code == 200, updated.text
    stale = client.get(BASE + "/profile", headers={"Cookie": f"{COOKIE}={old_cookie}"})
    assert stale.status_code == 401
    assert (
        client.post(
            BASE + "/access/login",
            headers=HEADERS,
            json={"phone": "6697654321", "password": "Kw26!a"},
        ).status_code
        == 200
    )

    # Operational CustomerOperationalPageV2 strict extra='forbid' remains intact!
    with _test_session_factory(client)() as session:
        row = (
            session.execute(
                sa.select(models.customer_phones).where(
                    models.customer_phones.c.customer_id == prof["id"],
                    models.customer_phones.c.status == "active",
                )
            )
            .mappings()
            .one()
        )
        assert row["captured_number"] == "6697654321"
        assert row["normalized_number"] == "+526697654321"

        # Enable blind cash policy briefly or verify directly via model validation check
        # operational=False has mobile_access; CustomerOperationalPageV2 keeps extra=forbid.
        non_op = list_customers_page(
            session, BRANCH_ID, query_text="6697654321",
            actor_id="018f6f73-2d0a-74f0-8f1c-000000000006",
        )
        assert "mobile_access" in non_op["items"][0]
        assert CustomerOperationalPageV2.model_config.get("extra") == "forbid"


def test_update_customer_scope_status_and_unlinked_phone_guards() -> None:
    client = client_with_mobile()
    branch_b = _second_branch(client)
    unlinked_a = _customer(client, "Sin Cuenta Movil A", phone="6694440001")
    cust_b = _customer(client, "Cliente B", phone="6694440002", branch_id=branch_b)
    cust_global = _customer(client, "Cliente Global", phone="6694440003", branch_id=None)

    cashier = _headers_for_role(client, "orders.create")
    reader = _headers_for_role(client, "orders.read")
    manager_a = _headers_for_role(client, "catalog.manage", branch_id=BRANCH_ID)

    # Read-only orders.read cannot edit customers.
    assert (
        client.put(
            f"/api/v1/customers/{unlinked_a['id']}",
            headers=reader,
            json={"branch_id": BRANCH_ID, "name": "Lectura"},
        ).status_code
        == 403
    )

    # Branch manager without orders.create (e.g. catalog.manage) CAN edit own-branch customers.
    mgr_session = client.get("/api/v1/auth/session", headers=manager_a).json()
    assert mgr_session["admin_capabilities"]["customers.edit"] is True
    assert mgr_session["admin_capabilities"]["customers.edit.organization"] is False
    mgr_ok = client.put(
        f"/api/v1/customers/{unlinked_a['id']}",
        headers=manager_a,
        json={
            "branch_id": BRANCH_ID,
            "name": "Editado Gerente",
            "phone": "6694441111",
            "status": "active",
        },
    )
    assert mgr_ok.status_code == 200, mgr_ok.text
    assert mgr_ok.json()["name"] == "Editado Gerente"
    assert mgr_ok.json()["phone"] == "6694441111"

    # Invalid non-string branch_id fails cleanly with 422 invalid_branch_id.
    bad_branch = client.put(
        f"/api/v1/customers/{unlinked_a['id']}",
        headers=_admin_headers(),
        json={"branch_id": ["x"], "name": "Nombre Malo"},
    )
    assert bad_branch.status_code == 422
    assert bad_branch.json()["detail"]["code"] == "invalid_branch_id"

    # Cashier can update name/email in own branch, but NOT unlinked phone or status.
    ok_edit = client.put(
        f"/api/v1/customers/{unlinked_a['id']}",
        headers=cashier,
        json={"branch_id": BRANCH_ID, "name": "Nombre Cajero", "email": "caja@example.test"},
    )
    assert ok_edit.status_code == 200, ok_edit.text

    deny_phone = client.put(
        f"/api/v1/customers/{unlinked_a['id']}",
        headers=cashier,
        json={"branch_id": BRANCH_ID, "phone": "6694449999"},
    )
    assert deny_phone.status_code == 403

    deny_status = client.put(
        f"/api/v1/customers/{unlinked_a['id']}",
        headers=cashier,
        json={"branch_id": BRANCH_ID, "status": "inactive"},
    )
    assert deny_status.status_code == 403

    # Branch A manager cannot edit Branch B or global customers (even passing branch_id=BRANCH_ID).
    assert (
        client.put(
            f"/api/v1/customers/{cust_b['id']}",
            headers=manager_a,
            json={"branch_id": BRANCH_ID, "name": "Secuestro B"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/customers/{cust_global['id']}",
            headers=manager_a,
            json={"branch_id": BRANCH_ID, "name": "Secuestro Global"},
        ).status_code
        == 403
    )

    # Invalid status fails closed with 422 invalid_customer_status.
    bad_status = client.put(
        f"/api/v1/customers/{unlinked_a['id']}",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "status": "paused"},
    )
    assert bad_status.status_code == 422
    assert bad_status.json()["detail"]["code"] == "invalid_customer_status"

    # Organization admin can update global customer without specifying branch_id.
    ok_global = client.put(
        f"/api/v1/customers/{cust_global['id']}",
        headers=_admin_headers(),
        json={"name": "Global Actualizado", "status": "active"},
    )
    assert ok_global.status_code == 200, ok_global.text
    assert ok_global.json()["name"] == "Global Actualizado"


def test_pre_auth_uuid_probe_and_strict_payload_types() -> None:
    client = client_with_mobile()
    target = _customer(client, "Cliente Estricto", phone="6695550001")
    source = _customer(client, "Cliente Fuente", phone="6695550002")
    cashier = _headers_for_role(client, "orders.create")
    leader = _headers_for_role(client, "orders.cancel")
    missing_id = str(uuid4())

    for actor in (cashier, leader):
        assert (
            client.post(
                f"/api/v1/customers/{missing_id}/mobile-password",
                headers=actor,
                json={"password": NEW_PASSWORD, "confirm_phone_last4": "0001"},
            ).status_code
            == 403
        )
        assert (
            client.delete(f"/api/v1/customers/{missing_id}", headers=actor).status_code == 403
        )
        assert (
            client.post(
                f"/api/v1/customers/{missing_id}/merge",
                headers=actor,
                json={"source_customer_ids": []},
            ).status_code
            == 403
        )

    assert (
        client.post(
            f"/api/v1/customers/{target['id']}/mobile-password",
            headers=_admin_headers(),
            json={"branch_id": BRANCH_ID, "password": 531698, "confirm_phone_last4": "0001"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/customers/{target['id']}/mobile-password",
            headers=_admin_headers(),
            json={"branch_id": BRANCH_ID, "password": NEW_PASSWORD, "confirm_phone_last4": 1},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/customers/{target['id']}/merge",
            headers=_admin_headers(),
            json={
                "branch_id": BRANCH_ID,
                "source_customer_ids": [source["id"]],
                "dry_run": "false",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/customers/{target['id']}/merge",
            headers=_admin_headers(),
            json={"branch_id": BRANCH_ID, "source_customer_ids": [123]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/customers/{target['id']}/merge",
            headers=_admin_headers(),
            json={"branch_id": ["x"], "source_customer_ids": [source["id"]]},
        ).status_code
        == 422
    )


def test_merge_does_not_promote_inactive_phone_to_primary() -> None:
    client = client_with_mobile()
    target = _customer(client, "Destino Sin Tel", phone=None)
    source = _customer(client, "Origen Tel Inactivo", phone="6693334444")
    with _test_session_factory(client)() as session:
        session.execute(
            sa.update(models.customer_phones)
            .where(models.customer_phones.c.customer_id == source["id"])
            .values(status="inactive", is_primary=True)
        )
        session.commit()

    merged = client.post(
        f"/api/v1/customers/{target['id']}/merge",
        headers=_admin_headers(),
        json={"branch_id": BRANCH_ID, "source_customer_ids": [source["id"]], "dry_run": False},
    )
    assert merged.status_code == 200, merged.text
    with _test_session_factory(client)() as session:
        rows = list(
            session.execute(
                sa.select(models.customer_phones).where(
                    models.customer_phones.c.customer_id == target["id"]
                )
            ).mappings()
        )
        assert len(rows) == 1
        assert rows[0]["status"] == "inactive"
        assert rows[0]["is_primary"] is False

    # Merging an active source phone into a target holding that same number as inactive
    # keeps the active phone and promotes it to is_primary=True.
    source_active = _customer(client, "Origen Tel Activo", phone="6693334444")
    merged_active = client.post(
        f"/api/v1/customers/{target['id']}/merge",
        headers=_admin_headers(),
        json={
            "branch_id": BRANCH_ID,
            "source_customer_ids": [source_active["id"]],
            "dry_run": False,
        },
    )
    assert merged_active.status_code == 200, merged_active.text
    with _test_session_factory(client)() as session:
        active_rows = list(
            session.execute(
                sa.select(models.customer_phones).where(
                    models.customer_phones.c.customer_id == target["id"],
                    models.customer_phones.c.status == "active",
                )
            ).mappings()
        )
        assert len(active_rows) == 1
        assert active_rows[0]["normalized_number"] == "+526693334444"
        assert active_rows[0]["is_primary"] is True
