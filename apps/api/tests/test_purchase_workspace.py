"""SR-WORKSPACE-001 presentation relation and precision regressions."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa
from restaurant_os import models
from restaurant_os.auth import create_session_token
from restaurant_os.config import get_settings
from sqlalchemy.orm import Session
from test_platform_api import (
    BRANCH_ID,
    _admin_headers,
    _client_with_seeded_database,
    _test_session_factory,
)

ITEM_ID = "018f6f73-2d0a-74f0-8f1c-000000000311"
BASE_UNIT_ID = "018f6f73-2d0a-74f0-8f1c-000000000301"
PACKAGE_UNIT_ID = "018f6f73-2d0a-74f0-8f1c-000000000303"


@pytest.mark.parametrize(
    ("path", "operation"),
    [
        ("/purchases/preview", "preview_purchase"),
        ("/purchases", "create_purchase_document"),
        ("/purchase-presentations/preview", "preview_presentation"),
        ("/recipes/product/preview", "preview_recipe"),
        ("/inventory/items/item/cost-preview", "preview_item_cost"),
        ("/products/product/modifier-configuration/copy", "copy_modifier_configuration"),
        (
            "/products/product/modifier-configuration/selection-preview",
            "preview_modifier_selection",
        ),
    ],
)
def test_workspace_storage_failure_does_not_expose_sql_or_parameters(
    monkeypatch, caplog, path, operation
):
    from restaurant_os import api
    from sqlalchemy.exc import SQLAlchemyError

    client = _client_with_seeded_database()
    marker = "SR-SENSITIVE-FOLIO-NOTES-PARAMETER"

    def fail(*args, **kwargs):
        raise SQLAlchemyError(f"INSERT SQL parameters={marker}")

    monkeypatch.setattr(api, operation, fail)
    response = client.post("/api/v1" + path, headers=_admin_headers(), json={})
    assert response.status_code == 503
    assert marker not in response.text
    assert marker not in caplog.text
    assert response.json()["detail"] == {
        "code": "database_unavailable",
        "message": "Storage is temporarily unavailable; retry the same command.",
    }


def _workspace():
    client = _client_with_seeded_database()
    headers = _admin_headers()
    suppliers = []
    for code in ("SR-SUP-1", "SR-SUP-2"):
        response = client.post(
            "/api/v1/suppliers",
            headers=headers,
            json={
                "code": code,
                "commercial_name": code,
                "branch_id": BRANCH_ID,
            },
        )
        assert response.status_code == 200, response.text
        suppliers.append(response.json()["id"])
    return client, headers, suppliers


def _presentation(supplier_id: str):
    return {
        "branch_id": BRANCH_ID,
        "supplier_id": supplier_id,
        "item_id": ITEM_ID,
        "code": "SR-PRES",
        "name": "Paquete explícito",
        "commercial_unit_id": PACKAGE_UNIT_ID,
        "base_unit_id": BASE_UNIT_ID,
        "commercial_quantity": "1",
        "usable_content": "5",
        "base_unit_yield": "5",
        "yield_percent": "1",
        "last_net_price": "0",
        "tax_rate": "0",
    }


def _effects(client):
    with _test_session_factory(client)() as session:
        return {
            table.name: list(session.execute(sa.select(table)).mappings())
            for table in (
                models.purchase_presentations,
                models.supplier_price_history,
                models.inventory_movements,
                models.inventory_cost_states,
                models.cash_movements,
                models.purchase_documents,
                models.purchase_document_lines,
                models.purchase_create_commands,
                models.purchase_update_commands,
                models.recipes,
                models.recipe_cost_calculations,
                models.audit_events,
            )
        }


@pytest.mark.parametrize("supplier_id", ["", "missing-supplier"])
def test_presentation_rejects_missing_provider_without_fallback(supplier_id):
    client, headers, _ = _workspace()
    before = _effects(client)
    response = client.post(
        "/api/v1/purchase-presentations",
        headers=headers,
        json=_presentation(supplier_id),
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "presentation_reference_not_found"
    assert _effects(client) == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("base_unit_id", "018f6f73-2d0a-74f0-8f1c-000000000302"),
        ("commercial_unit_id", "missing-unit"),
        ("usable_content", "0"),
        ("base_unit_yield", ""),
        ("usable_content", "NaN"),
        ("last_net_price", "Infinity"),
        ("base_unit_yield", "1000000000000"),
        ("tax_rate", "-1"),
    ],
)
def test_presentation_rejects_invalid_relations_or_decimals(field, value):
    client, headers, suppliers = _workspace()
    before = _effects(client)
    response = client.post(
        "/api/v1/purchase-presentations",
        headers=headers,
        json={**_presentation(suppliers[0]), field: value},
    )
    assert response.status_code == 409, response.text
    assert _effects(client) == before


def test_presentation_explicit_zero_and_price_update_do_not_receive_inventory():
    client, headers, suppliers = _workspace()
    before = _effects(client)
    created = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    )
    assert created.status_code == 200, created.text
    assert Decimal(str(created.json()["last_net_price"])) == 0
    assert Decimal(str(created.json()["tax_rate"])) == 0
    updated = client.put(
        f"/api/v1/purchase-presentations/{created.json()['id']}/price",
        headers=headers,
        json={"net_price": "0"},
    )
    assert updated.status_code == 200, updated.text
    assert Decimal(str(updated.json()["cost_per_base_unit"])) == 0
    after = _effects(client)
    for table in ("inventory_movements", "inventory_cost_states", "cash_movements"):
        assert after[table] == before[table]


def test_purchase_presentation_listing_names_related_product_and_supplier():
    client, headers, suppliers = _workspace()
    created = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    )
    assert created.status_code == 200, created.text
    listed = client.get(
        "/api/v1/purchase-presentations",
        headers=headers,
        params={"branch_id": BRANCH_ID},
    )
    assert listed.status_code == 200, listed.text
    selected = next(item for item in listed.json() if item["id"] == created.json()["id"])
    assert selected["item_name"]
    assert selected["item_sku"]
    assert selected["supplier_name"] == "SR-SUP-1"


def test_draft_update_is_versioned_idempotent_audited_and_has_no_domain_effects():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "draft-edit-create"},
        json=payload,
    )
    assert created.status_code == 200, created.text
    assert created.json()["version"] == 1
    update_payload = {
        **payload,
        "folio": "SR-NOTE-EDITED",
        "lines": [{**payload["lines"][0], "quantity": "3"}],
    }
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=update_payload)
    assert preview.status_code == 200, preview.text
    request = {
        **update_payload,
        "expected_version": 1,
    }
    before = _effects(client)
    edit_headers = {
        **headers,
        "Idempotency-Key": "draft-edit-command",
        "If-Purchase-Preview": preview.json()["context_fingerprint"],
    }
    edited = client.put(
        f"/api/v1/purchases/{created.json()['id']}", headers=edit_headers, json=request
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2
    assert edited.json()["folio"] == "SR-NOTE-EDITED"
    assert len(edited.json()["lines"]) == 1
    replay = client.put(
        f"/api/v1/purchases/{created.json()['id']}", headers=edit_headers, json=request
    )
    assert replay.status_code == 200, replay.text
    assert replay.json() == edited.json()
    after = _effects(client)
    for table in ("inventory_movements", "inventory_cost_states", "cash_movements"):
        assert after[table] == before[table]
    events = [
        row for row in after["audit_events"]
        if row["entity_id"] == created.json()["id"] and row["action"] == "purchase.updated"
    ]
    assert len(events) == 1
    assert events[0]["payload"]["previous_version"] == 1
    assert events[0]["payload"]["version"] == 2
    assert len(after["purchase_update_commands"]) == len(before["purchase_update_commands"]) + 1
    conflicting_replay = client.put(
        f"/api/v1/purchases/{created.json()['id']}",
        headers=edit_headers,
        json={**request, "folio": "DIFFERENT-INTENT"},
    )
    assert conflicting_replay.status_code == 409, conflicting_replay.text
    assert conflicting_replay.json()["detail"]["code"] == "purchase_update_idempotency_conflict"
    stale = client.put(
        f"/api/v1/purchases/{created.json()['id']}",
        headers={**edit_headers, "Idempotency-Key": "draft-edit-stale"},
        json={**request, "folio": "STALE"},
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["detail"]["code"] == "purchase_version_conflict"


def test_header_only_draft_update_does_not_report_business_lines_as_changed():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "header-only-create"},
        json=payload,
    ).json()
    changed = {**payload, "notes": "Sólo cambió el encabezado"}
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=changed).json()

    edited = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={
            **headers,
            "Idempotency-Key": "header-only-update",
            "If-Purchase-Preview": preview["context_fingerprint"],
        },
        json={**changed, "expected_version": 1},
    )

    assert edited.status_code == 200, edited.text
    audit = next(
        row
        for row in _effects(client)["audit_events"]
        if row["entity_id"] == created["id"] and row["action"] == "purchase.updated"
    )
    assert "notes" in audit["payload"]["changed_fields"]
    assert "lines" not in audit["payload"]["changed_fields"]


def test_draft_update_enforces_manage_permission_actor_replay_and_branch_scope():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "auth-update-create"},
        json=payload,
    ).json()
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload).json()
    now = datetime(2026, 10, 27, tzinfo=UTC)
    read_user = "018f6f73-2d0a-74f0-8f1c-000000009981"
    manage_user = "018f6f73-2d0a-74f0-8f1c-000000009982"
    read_role = "018f6f73-2d0a-74f0-8f1c-000000009983"
    manage_role = "018f6f73-2d0a-74f0-8f1c-000000009984"
    foreign_branch = "018f6f73-2d0a-74f0-8f1c-000000009985"
    with _test_session_factory(client)() as session:
        branch = dict(
            session.execute(
                sa.select(models.branches).where(models.branches.c.id == BRANCH_ID)
            ).mappings().one()
        )
        session.execute(
            models.branches.insert().values(
                **{
                    **branch,
                    "id": foreign_branch,
                    "name": "Sucursal alcance alterno",
                    "code": "SCOPE-B",
                }
            )
        )
        session.execute(
            models.roles.insert(),
            [
                {
                    "id": read_role,
                    "organization_id": created["organization_id"],
                    "name": "Purchase reader",
                    "scope": "branch",
                    "created_at": now,
                },
                {
                    "id": manage_role,
                    "organization_id": created["organization_id"],
                    "name": "Purchase manager",
                    "scope": "branch",
                    "created_at": now,
                },
            ],
        )
        session.execute(
            models.users.insert(),
            [
                {
                    "id": read_user,
                    "organization_id": created["organization_id"],
                    "email": "purchase-reader@example.test",
                    "display_name": "Purchase reader",
                    "status": "active",
                    "created_at": now,
                    "updated_at": now,
                },
                {
                    "id": manage_user,
                    "organization_id": created["organization_id"],
                    "email": "purchase-manager@example.test",
                    "display_name": "Purchase manager",
                    "status": "active",
                    "created_at": now,
                    "updated_at": now,
                },
            ],
        )
        permission_ids = dict(
            session.execute(
                sa.select(models.permissions.c.code, models.permissions.c.id).where(
                    models.permissions.c.code.in_({"purchases.read", "purchases.manage"})
                )
            ).all()
        )
        session.execute(
            models.role_permissions.insert(),
            [
                {"role_id": read_role, "permission_id": permission_ids["purchases.read"]},
                {"role_id": manage_role, "permission_id": permission_ids["purchases.read"]},
                {"role_id": manage_role, "permission_id": permission_ids["purchases.manage"]},
            ],
        )
        session.execute(
            models.user_roles.insert(),
            [
                {"user_id": read_user, "role_id": read_role, "branch_id": BRANCH_ID},
                {"user_id": manage_user, "role_id": manage_role, "branch_id": BRANCH_ID},
            ],
        )
        session.commit()
    read_token = create_session_token({"sub": read_user}, get_settings().secret_key)
    manager_token = create_session_token({"sub": manage_user}, get_settings().secret_key)
    read_headers = {"Authorization": f"Bearer {read_token}"}
    manager_headers = {"Authorization": f"Bearer {manager_token}"}
    request_headers = {
        "Idempotency-Key": "auth-update-command",
        "If-Purchase-Preview": preview["context_fingerprint"],
    }
    before = _effects(client)
    listed = client.get(f"/api/v1/purchases?branch_id={BRANCH_ID}", headers=read_headers)
    assert listed.status_code == 200
    denied = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={**read_headers, **request_headers},
        json={**payload, "expected_version": 1},
    )
    assert denied.status_code == 403, denied.text
    after_denial = _effects(client)
    for table in (
        "inventory_movements",
        "inventory_cost_states",
        "cash_movements",
        "purchase_documents",
        "purchase_document_lines",
        "purchase_update_commands",
    ):
        assert after_denial[table] == before[table]
    edited = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={**headers, **request_headers},
        json={**payload, "expected_version": 1},
    )
    assert edited.status_code == 200, edited.text
    actor_replay = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={**manager_headers, **request_headers},
        json={**payload, "expected_version": 1},
    )
    assert actor_replay.status_code == 409, actor_replay.text
    assert actor_replay.json()["detail"]["code"] == "purchase_update_idempotency_conflict"
    after_edit = _effects(client)
    immutable_branch = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={
            **headers,
            "Idempotency-Key": "auth-update-immutable-branch",
            "If-Purchase-Preview": preview["context_fingerprint"],
        },
        json={**payload, "branch_id": foreign_branch, "expected_version": 2},
    )
    assert immutable_branch.status_code == 409, immutable_branch.text
    assert immutable_branch.json()["detail"]["code"] == "purchase_branch_immutable"
    foreign_scope = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={
            **manager_headers,
            "Idempotency-Key": "auth-update-foreign-branch",
            "If-Purchase-Preview": preview["context_fingerprint"],
        },
        json={
            **payload,
            "branch_id": foreign_branch,
            "expected_version": 2,
        },
    )
    assert foreign_scope.status_code == 403, foreign_scope.text
    after_scope_denial = _effects(client)
    for table in (
        "inventory_movements",
        "inventory_cost_states",
        "cash_movements",
        "purchase_documents",
        "purchase_document_lines",
        "purchase_update_commands",
    ):
        assert after_scope_denial[table] == after_edit[table]
    with _test_session_factory(client)() as session:
        session.execute(
            models.role_permissions.delete().where(
                models.role_permissions.c.role_id == manage_role,
                models.role_permissions.c.permission_id == permission_ids["purchases.manage"],
            )
        )
        session.commit()
    revoked = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={
            **manager_headers,
            "Idempotency-Key": "auth-update-revoked",
            "If-Purchase-Preview": preview["context_fingerprint"],
        },
        json={**payload, "expected_version": 2},
    )
    assert revoked.status_code == 403, revoked.text


def test_edited_draft_requires_current_version_to_confirm_or_discard():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "draft-transition-create"},
        json=payload,
    ).json()
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload).json()
    edited = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={
            **headers,
            "Idempotency-Key": "draft-transition-edit",
            "If-Purchase-Preview": preview["context_fingerprint"],
        },
        json={**payload, "expected_version": 1},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2
    before = _effects(client)
    missing = client.post(
        f"/api/v1/purchases/{created['id']}/confirm",
        headers={**headers, "Idempotency-Key": "draft-transition-missing-version"},
        json={"branch_id": BRANCH_ID},
    )
    assert missing.status_code == 409, missing.text
    assert missing.json()["detail"]["code"] == "purchase_version_required"
    stale_confirm = client.post(
        f"/api/v1/purchases/{created['id']}/confirm",
        headers={**headers, "Idempotency-Key": "draft-transition-stale-confirm"},
        json={"branch_id": BRANCH_ID, "expected_version": 1},
    )
    assert stale_confirm.status_code == 409, stale_confirm.text
    assert stale_confirm.json()["detail"]["code"] == "purchase_version_conflict"
    stale_discard = client.post(
        f"/api/v1/purchases/{created['id']}/discard",
        headers=headers,
        json={"reason": "stale", "expected_version": 1},
    )
    assert stale_discard.status_code == 409, stale_discard.text
    assert stale_discard.json()["detail"]["code"] == "purchase_version_conflict"
    assert _effects(client) == before
    discarded = client.post(
        f"/api/v1/purchases/{created['id']}/discard",
        headers=headers,
        json={"reason": "captura duplicada", "expected_version": 2},
    )
    assert discarded.status_code == 200, discarded.text
    assert discarded.json()["status"] == "cancelled"
    assert len(discarded.json()["lines"]) == len(payload["lines"])
    assert discarded.json()["inventory_movements"] == []
    assert discarded.json()["cash_movements"] == []


def test_stale_draft_discard_cannot_cancel_a_purchase_confirmed_by_another_actor():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "discard-confirm-create"},
        json=payload,
    ).json()
    confirmed = client.post(
        f"/api/v1/purchases/{created['id']}/confirm",
        headers={**headers, "Idempotency-Key": "discard-confirm-command"},
        json={"branch_id": BRANCH_ID, "expected_version": 1},
    )
    assert confirmed.status_code == 200, confirmed.text
    before = _effects(client)

    stale_discard = client.post(
        f"/api/v1/purchases/{created['id']}/discard",
        headers=headers,
        json={"reason": "Fila obsoleta", "expected_version": 1},
    )

    assert stale_discard.status_code == 409, stale_discard.text
    assert stale_discard.json()["detail"]["code"] == "purchase_state_conflict"
    assert _effects(client) == before


def test_edited_draft_can_be_confirmed_with_its_current_version():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "edited-confirm-create"},
        json=payload,
    ).json()
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload).json()
    edited = client.put(
        f"/api/v1/purchases/{created['id']}",
        headers={
            **headers,
            "Idempotency-Key": "edited-confirm-update",
            "If-Purchase-Preview": preview["context_fingerprint"],
        },
        json={**payload, "expected_version": 1},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2

    confirmed = client.post(
        f"/api/v1/purchases/{created['id']}/confirm",
        headers={**headers, "Idempotency-Key": "edited-confirm-command"},
        json={"branch_id": BRANCH_ID, "expected_version": 2},
    )

    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["version"] == 2
    assert confirmed.json()["inventory_movements"]


def test_draft_update_rolls_back_lines_version_and_receipt_if_audit_fails(monkeypatch):
    from restaurant_os import purchase_commands

    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "draft-rollback-create"},
        json=payload,
    ).json()
    changed = {**payload, "folio": "ROLLBACK-EDIT", "lines": [payload["lines"][0]]}
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=changed).json()
    before = _effects(client)

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic purchase audit failure")

    monkeypatch.setattr(purchase_commands, "_audit", fail)
    with pytest.raises(RuntimeError, match="synthetic purchase audit failure"):
        client.put(
            f"/api/v1/purchases/{created['id']}",
            headers={
                **headers,
                "Idempotency-Key": "draft-rollback-edit",
                "If-Purchase-Preview": preview["context_fingerprint"],
            },
            json={**changed, "expected_version": 1},
        )
    assert _effects(client) == before


def test_draft_update_rolls_back_if_command_receipt_cannot_be_inserted(monkeypatch):
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "receipt-rollback-create"},
        json=payload,
    ).json()
    changed = {**payload, "folio": "RECEIPT-ROLLBACK"}
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=changed).json()
    before = _effects(client)
    original_execute = Session.execute

    def fail_receipt(session, statement, *args, **kwargs):
        if getattr(statement, "table", None) is models.purchase_update_commands:
            raise RuntimeError("synthetic purchase command receipt failure")
        return original_execute(session, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", fail_receipt)
    with pytest.raises(RuntimeError, match="synthetic purchase command receipt failure"):
        client.put(
            f"/api/v1/purchases/{created['id']}",
            headers={
                **headers,
                "Idempotency-Key": "receipt-rollback-update",
                "If-Purchase-Preview": preview["context_fingerprint"],
            },
            json={**changed, "expected_version": 1},
        )
    assert _effects(client) == before


@pytest.mark.parametrize("field", ["usable_content", "base_unit_yield"])
def test_presentation_update_does_not_replace_zero_with_previous_yield(field):
    client, headers, suppliers = _workspace()
    created = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    )
    assert created.status_code == 200
    before = _effects(client)
    rejected = client.put(
        f"/api/v1/purchase-presentations/{created.json()['id']}", headers=headers, json={field: "0"}
    )
    assert rejected.status_code == 409, rejected.text
    assert _effects(client) == before


def _purchase_payload(supplier_id: str, presentation_id: str):
    return {
        "branch_id": BRANCH_ID,
        "supplier_id": supplier_id,
        "document_type": "note",
        "folio": "SR-NOTE-001",
        "document_date": "2026-09-30",
        "paid_from_cash": False,
        "payment_method": "other",
        "lines": [
            {
                "presentation_id": presentation_id,
                "quantity": "2",
                "unit_price": "250",
                "discount": "1",
                "tax": "40",
            },
            {
                "presentation_id": presentation_id,
                "quantity": "1",
                "unit_price": "19.99",
                "discount": "0.29",
                "tax": "3.15",
            },
            {
                "presentation_id": presentation_id,
                "quantity": "0.5",
                "unit_price": "0.29",
                "discount": "0",
                "tax": "0.02",
            },
        ],
    }


def test_presentation_reassigns_supplier_and_commercial_unit_without_rewriting_history():
    client, headers, suppliers = _workspace()
    created = client.post(
        "/api/v1/purchase-presentations", headers=headers,
        json={**_presentation(suppliers[0]), "last_net_price": "91.05"},
    ).json()
    purchase = client.post(
        "/api/v1/purchases", headers=headers,
        json=_purchase_payload(suppliers[0], created["id"]),
    )
    assert purchase.status_code == 200, purchase.text
    before = _effects(client)
    response = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
        json={"supplier_id": suppliers[1], "commercial_unit_id": BASE_UNIT_ID,
              "expected_updated_at": created["updated_at"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["supplier_id"] == suppliers[1]
    assert response.json()["commercial_unit_id"] == BASE_UNIT_ID
    after = _effects(client)
    for table in ("purchase_documents", "purchase_document_lines", "inventory_movements",
                  "inventory_cost_states", "cash_movements", "recipes", "recipe_cost_calculations"):
        assert after[table] == before[table], table
    assert after["supplier_price_history"][:-1] == before["supplier_price_history"]
    event = after["audit_events"][-1]["payload"]
    assert event["before"]["supplier_id"] == suppliers[0]
    assert event["after"]["supplier_id"] == suppliers[1]
    confirmed = client.post(
        f"/api/v1/purchases/{purchase.json()['id']}/confirm",
        headers={**headers, "Idempotency-Key": "presentation-correction-history"}, json={},
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["supplier_id"] == suppliers[0]
    with _test_session_factory(client)() as session:
        catalog = session.execute(sa.select(models.purchase_presentations).where(
            models.purchase_presentations.c.id == created["id"]
        )).mappings().one()
        assert catalog["supplier_id"] == suppliers[1]
        assert catalog["last_net_price"] == Decimal("91.05")
        lines = session.execute(sa.select(models.purchase_document_lines)).mappings().all()
        assert all(line["presentation_snapshot"]["supplier_id"] == suppliers[0] for line in lines)
        assert all(line["presentation_snapshot"]["commercial_unit_id"] == PACKAGE_UNIT_ID
                   for line in lines)


def test_presentation_metadata_edit_preserves_legacy_cost_and_preview_matches_save():
    client, headers, suppliers = _workspace()
    created = client.post(
        "/api/v1/purchase-presentations", headers=headers,
        json={**_presentation(suppliers[0]), "usable_content": "1", "base_unit_yield": "0.45",
              "last_net_price": "91.05"},
    ).json()
    with _test_session_factory(client)() as session:
        session.execute(sa.update(models.purchase_presentations).where(
            models.purchase_presentations.c.id == created["id"]
        ).values(cost_per_base_unit=Decimal("202.333333")))
        session.commit()
    payload = {**_presentation(suppliers[1]), "presentation_id": created["id"],
               "usable_content": "1", "base_unit_yield": "0.45", "last_net_price": "91.05"}
    preview = client.post("/api/v1/purchase-presentations/preview", headers=headers, json=payload)
    assert preview.status_code == 200, preview.text
    assert Decimal(preview.json()["cost_per_base_unit"]) == Decimal("202.333333")
    assert preview.json()["content_cost_mismatch"] is True
    payload.pop("presentation_id")
    payload["expected_updated_at"] = created["updated_at"]
    saved = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers, json=payload
    )
    assert saved.status_code == 200, saved.text
    assert Decimal(str(saved.json()["cost_per_base_unit"])) == Decimal("202.333333")
    corrected = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
        json={"usable_content": "0.45", "expected_updated_at": saved.json()["updated_at"]},
    )
    assert corrected.status_code == 200, corrected.text
    assert Decimal(str(corrected.json()["cost_per_base_unit"])) == Decimal("202.333333")


def test_legacy_purchase_snapshot_confirms_without_guessing_catalog_conversion():
    client, headers, suppliers = _workspace()
    created = client.post("/api/v1/purchase-presentations", headers=headers,
                          json=_presentation(suppliers[0])).json()
    purchase = client.post("/api/v1/purchases", headers=headers,
                           json=_purchase_payload(suppliers[0], created["id"])).json()
    with _test_session_factory(client)() as session:
        session.execute(sa.update(models.purchase_document_lines).where(
            models.purchase_document_lines.c.purchase_document_id == purchase["id"]
        ).values(presentation_snapshot={
            "base_unit_id": BASE_UNIT_ID, "usable_content": "5",
            "commercial_unit_id": PACKAGE_UNIT_ID,
        }))
        session.commit()
    confirmed = client.post(
        f"/api/v1/purchases/{purchase['id']}/confirm",
        headers={**headers, "Idempotency-Key": "legacy-presentation-confirm"}, json={},
    )
    assert confirmed.status_code == 200, confirmed.text
    with _test_session_factory(client)() as session:
        catalog_price = session.scalar(sa.select(models.purchase_presentations.c.last_net_price)
            .where(models.purchase_presentations.c.id == created["id"]))
        assert catalog_price == Decimal("0")
        assert session.scalar(sa.select(sa.func.count()).select_from(
            models.inventory_movements).where(
                models.inventory_movements.c.source_id == purchase["id"])) == 3
        snapshots = session.scalars(
            sa.select(models.purchase_document_lines.c.presentation_snapshot).where(
                models.purchase_document_lines.c.purchase_document_id == purchase["id"])
        ).all()
        assert all(snapshot == {"base_unit_id": BASE_UNIT_ID, "usable_content": "5",
                                "commercial_unit_id": PACKAGE_UNIT_ID} for snapshot in snapshots)


@pytest.mark.parametrize("version", [None, "2000-01-01T00:00:00Z", "invalid"])
def test_presentation_reassignment_requires_current_version(version):
    client, headers, suppliers = _workspace()
    created = client.post("/api/v1/purchase-presentations", headers=headers,
                          json=_presentation(suppliers[0])).json()
    before = _effects(client)
    response = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
        json={"supplier_id": suppliers[1], "expected_updated_at": version},
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "presentation_version_conflict"
    assert _effects(client) == before


@pytest.mark.parametrize("field,value", [
    ("supplier_id", "missing"), ("commercial_unit_id", "missing"),
    ("item_id", "missing"), ("base_unit_id", PACKAGE_UNIT_ID), ("code", "OTHER"),
])
def test_presentation_correction_rejects_invalid_references_atomically(field, value):
    client, headers, suppliers = _workspace()
    created = client.post("/api/v1/purchase-presentations", headers=headers,
                          json=_presentation(suppliers[0])).json()
    before = _effects(client)
    response = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
        json={field: value, "expected_updated_at": created["updated_at"]},
    )
    assert response.status_code == 409, response.text
    assert _effects(client) == before


@pytest.mark.parametrize("status", ["inactive", "suspended"])
def test_presentation_correction_rejects_unavailable_supplier(status):
    client, headers, suppliers = _workspace()
    created = client.post("/api/v1/purchase-presentations", headers=headers,
                          json=_presentation(suppliers[0])).json()
    with _test_session_factory(client)() as session:
        session.execute(sa.update(models.suppliers).where(
            models.suppliers.c.id == suppliers[1]).values(status=status))
        session.commit()
    before = _effects(client)
    response = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
        json={"supplier_id": suppliers[1], "expected_updated_at": created["updated_at"]},
    )
    assert response.status_code == 409
    assert _effects(client) == before


def test_presentation_correction_rolls_back_if_audit_fails(monkeypatch):
    from restaurant_os import operations

    client, headers, suppliers = _workspace()
    created = client.post("/api/v1/purchase-presentations", headers=headers,
                          json=_presentation(suppliers[0])).json()
    before = _effects(client)

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic audit failure")

    monkeypatch.setattr(operations, "_audit", fail)
    with pytest.raises(RuntimeError, match="synthetic audit failure"):
        client.put(f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
                   json={"supplier_id": suppliers[1], "expected_updated_at": created["updated_at"]})
    assert _effects(client) == before


def test_presentation_correction_preserves_internal_precision_and_rejects_stale_retry():
    client, headers, suppliers = _workspace()
    raw = {**_presentation(suppliers[0]), "last_net_price": "123.456789",
           "usable_content": "0.456789", "base_unit_yield": "0.456789", "tax_rate": "0.123456"}
    created = client.post("/api/v1/purchase-presentations", headers=headers, json=raw).json()
    corrected = {**raw, "supplier_id": suppliers[1], "expected_updated_at": created["updated_at"]}
    result = client.put(f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
                        json=corrected)
    assert result.status_code == 200, result.text
    for field in ("last_net_price", "usable_content", "base_unit_yield", "tax_rate",
                  "cost_per_base_unit"):
        assert Decimal(str(result.json()[field])) == Decimal(str(created[field]))
    before = _effects(client)
    retry = client.put(f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
                       json=corrected)
    assert retry.status_code == 409
    assert _effects(client) == before


@pytest.mark.parametrize("foreign", ["supplier", "unit", "disabled_branch"])
def test_presentation_correction_enforces_organization_and_branch_references(foreign):
    client, headers, suppliers = _workspace()
    created = client.post("/api/v1/purchase-presentations", headers=headers,
                          json=_presentation(suppliers[0])).json()
    with _test_session_factory(client)() as session:
        original = dict(session.execute(sa.select(models.organizations)).mappings().first())
        other_org = "018f6f73-2d0a-74f0-8f1c-000000009999"
        session.execute(models.organizations.insert().values(**{**original, "id": other_org}))
        if foreign == "supplier":
            session.execute(sa.update(models.suppliers).where(
                models.suppliers.c.id == suppliers[1]).values(organization_id=other_org))
        elif foreign == "unit":
            session.execute(sa.update(models.inventory_units).where(
                models.inventory_units.c.id == BASE_UNIT_ID).values(organization_id=other_org))
        else:
            session.execute(models.supplier_branch_terms.insert().values(
                supplier_id=suppliers[1], branch_id=BRANCH_ID,
                is_enabled=False, updated_at=original["updated_at"]))
        session.commit()
    before = _effects(client)
    response = client.put(
        f"/api/v1/purchase-presentations/{created['id']}", headers=headers,
        json={"supplier_id": suppliers[1], "branch_id": BRANCH_ID,
              "commercial_unit_id": BASE_UNIT_ID, "expected_updated_at": created["updated_at"]},
    )
    assert response.status_code == 409, response.text
    assert _effects(client) == before


def test_supplier_catalog_exception_is_explicit_audited_and_does_not_reprice_catalog():
    client, headers, suppliers = _workspace()
    first_payload = _presentation(suppliers[0])
    first_payload.update({"code": "SR-PRES-CATALOG", "last_net_price": "125"})
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=first_payload
    ).json()
    payload = _purchase_payload(suppliers[1], presentation["id"])
    payload["lines"] = [payload["lines"][0]]

    before = _effects(client)
    rejected = client.post("/api/v1/purchases/preview", headers=headers, json=payload)
    assert rejected.status_code == 409
    assert rejected.json()["detail"]["code"] == "purchase_presentation_not_found"
    assert _effects(client) == before

    payload["supplier_catalog_exception"] = True
    missing_reason = client.post("/api/v1/purchases/preview", headers=headers, json=payload)
    assert missing_reason.status_code == 409
    assert missing_reason.json()["detail"]["code"] == "purchase_supplier_exception_reason_required"
    assert _effects(client) == before

    payload["supplier_catalog_exception_reason"] = "Compra urgente por desabasto"
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload)
    assert preview.status_code == 200, preview.text
    snapshot = preview.json()["lines"][0]["presentation_snapshot"]
    assert snapshot["supplier_catalog_exception"] is True
    assert snapshot["purchase_supplier_id"] == suppliers[1]
    assert snapshot["catalog_supplier_id"] == suppliers[0]
    assert snapshot["supplier_catalog_exception_reason"] == "Compra urgente por desabasto"

    created = client.post(
        "/api/v1/purchases",
        headers={
            **headers,
            "Idempotency-Key": "purchase-exception-command-1",
            "If-Purchase-Preview": preview.json()["context_fingerprint"],
        },
        json=payload,
    )
    assert created.status_code == 200, created.text
    confirmed = client.post(
        f"/api/v1/purchases/{created.json()['id']}/confirm",
        headers={**headers, "Idempotency-Key": "purchase-exception-confirm-1"},
        json={},
    )
    assert confirmed.status_code == 200, confirmed.text

    after = _effects(client)
    catalog_row = next(
        row
        for row in after["purchase_presentations"]
        if row["id"] == presentation["id"]
    )
    assert Decimal(str(catalog_row["last_net_price"])) == Decimal("125")
    assert after["supplier_price_history"] == before["supplier_price_history"]
    created_audit = next(
        row for row in after["audit_events"] if row["action"] == "purchase.created"
    )
    assert created_audit["payload"]["supplier_catalog_exception_lines"] == 1
    assert "Compra urgente" not in str(created_audit["payload"])


def test_purchase_preview_is_pure_and_matches_document_calculations():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    before = _effects(client)
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload)
    assert preview.status_code == 200, preview.text
    assert _effects(client) == before
    data = preview.json()
    assert data["source"] == "python"
    assert len(data["context_fingerprint"]) == 64
    assert data["total"] == "562.015000"
    assert data["cash_total_cents"] == 56202
    persisted = client.post("/api/v1/purchases", headers=headers, json=payload)
    assert persisted.status_code == 200, persisted.text
    for key in ("subtotal", "discount_total", "tax_total", "total"):
        assert Decimal(data[key]) == Decimal(persisted.json()[key])
    assert len(data["lines"]) == len(persisted.json()["lines"]) == 3


def test_purchase_delivery_name_is_optional_trimmed_persisted_and_replayed():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = {
        **_purchase_payload(suppliers[0], presentation["id"]),
        "delivered_by_name": "  Ana López  ",
    }
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["delivered_by_name"] == "Ana López"
    command_headers = {
        **headers,
        "Idempotency-Key": "sr-delivery-name-001",
        "If-Purchase-Preview": preview.json()["context_fingerprint"],
    }
    created = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert created.status_code == 200, created.text
    assert created.json()["delivered_by_name"] == "Ana López"
    replay = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json() == created.json()
    listed = client.get(f"/api/v1/purchases?branch_id={BRANCH_ID}", headers=headers)
    assert listed.status_code == 200, listed.text
    assert next(row for row in listed.json() if row["id"] == created.json()["id"])[
        "delivered_by_name"
    ] == "Ana López"


@pytest.mark.parametrize("value", [123, "x" * 161])
def test_purchase_delivery_name_rejects_invalid_value_without_effects(value):
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = {
        **_purchase_payload(suppliers[0], presentation["id"]),
        "delivered_by_name": value,
    }
    before = _effects(client)
    for endpoint in ("/api/v1/purchases/preview", "/api/v1/purchases"):
        response = client.post(
            endpoint,
            headers={**headers, "Idempotency-Key": "sr-invalid-delivery-name"},
            json=payload,
        )
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == "workspace_payload_invalid"
    assert _effects(client) == before


def test_presentation_preview_does_not_create_catalog():
    client, headers, suppliers = _workspace()
    before = _effects(client)
    preview = client.post(
        "/api/v1/purchase-presentations/preview",
        headers=headers,
        json={**_presentation(suppliers[0]), "last_net_price": "19.99"},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["cost_per_base_unit"] == "3.998000"
    assert preview.json()["source"] == "python"
    assert _effects(client) == before


def test_recipe_preview_uses_canonical_waste_without_creating_version():
    client, headers, _ = _workspace()
    before = _effects(client)
    factory = _test_session_factory(client)
    with factory() as session:
        versions_before = list(session.execute(sa.select(models.recipes)).mappings())
    response = client.post(
        "/api/v1/recipes/018f6f73-2d0a-74f0-8f1c-000000000111/preview",
        headers=headers,
        json={
            "branch_id": BRANCH_ID,
            "yield_quantity": "2",
            "yield_unit_id": PACKAGE_UNIT_ID,
            "components": [
                {
                    "item_id": ITEM_ID,
                    "unit_id": BASE_UNIT_ID,
                    "net_quantity": "9",
                    "waste_rate": "0.1",
                }
            ],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["breakdown"][0]["gross_quantity"] == "10.000000"
    assert response.json()["source"] == "python"
    assert _effects(client) == before
    with factory() as session:
        assert list(session.execute(sa.select(models.recipes)).mappings()) == versions_before


@pytest.mark.parametrize(
    "line_update",
    [
        {"unit_price": "NaN"},
        {"quantity": "Infinity"},
        {"quantity": "0.0000001"},
        {"quantity": "999999999999", "unit_price": "999999999999"},
        {"computed_total": "0"},
    ],
)
def test_purchase_preview_and_writer_reject_invalid_decimal_lines(line_update):
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    payload["lines"][-1].update(line_update)
    before = _effects(client)
    for endpoint in ("/api/v1/purchases/preview", "/api/v1/purchases"):
        response = client.post(endpoint, headers=headers, json=payload)
        assert response.status_code == 409, response.text
    assert _effects(client) == before


def test_preview_payload_size_limit_rejects_before_processing():
    client, headers, _ = _workspace()
    response = client.post(
        "/api/v1/purchases/preview", headers=headers, json={"notes": "x" * 300000}
    )
    assert response.status_code == 413, response.text


def test_body_limit_counts_chunks_before_dispatch_even_with_false_content_length():
    import asyncio

    from restaurant_os.workspace_body_limit import WorkspaceBodyLimitMiddleware

    dispatched = []
    responses = []
    chunks = iter(
        [
            {"type": "http.request", "body": b"x" * 131072, "more_body": True},
            {"type": "http.request", "body": b"x" * 131073, "more_body": False},
        ]
    )

    async def app(scope, receive, send):
        dispatched.append(True)

    async def receive():
        return next(chunks)

    async def send(message):
        responses.append(message)

    asyncio.run(
        WorkspaceBodyLimitMiddleware(app)(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/purchases",
                "headers": [(b"content-length", b"1")],
            },
            receive,
            send,
        )
    )
    assert dispatched == []
    assert responses[0]["status"] == 413


def test_new_presentation_preview_requires_explicit_commercial_unit():
    client, headers, suppliers = _workspace()
    payload = _presentation(suppliers[0])
    del payload["commercial_unit_id"]
    before = _effects(client)
    response = client.post("/api/v1/purchase-presentations/preview", headers=headers, json=payload)
    assert response.status_code == 409, response.text
    assert _effects(client) == before


def test_item_cost_preview_is_pure_and_explicit_about_missing_cost():
    client, headers, _ = _workspace()
    before = _effects(client)
    response = client.post(
        f"/api/v1/inventory/items/{ITEM_ID}/cost-preview",
        headers=headers,
        json={"branch_id": BRANCH_ID, "tax_rate": "0", "waste_rate": "0"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["source"] == "python"
    assert response.json()["cost_source"] in {"unavailable", "inventory_last_receipt"}
    assert _effects(client) == before


def test_purchase_creation_recovers_same_id_after_lost_response_and_rejects_key_reuse():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    command_headers = {**headers, "Idempotency-Key": "sr-create-note-key-001"}
    created = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert created.status_code == 200, created.text
    baseline = _effects(client)
    replay = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == created.json()["id"]
    assert replay.json() == created.json()
    assert _effects(client) == baseline

    conflict = client.post(
        "/api/v1/purchases", headers=command_headers, json={**payload, "folio": "SR-NOTE-OTHER"}
    )
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["detail"]["code"] == "purchase_creation_idempotency_conflict"
    assert _effects(client) == baseline


def test_keyed_creation_and_preview_require_explicit_price():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    del payload["lines"][-1]["unit_price"]
    before = _effects(client)
    for path in ("/api/v1/purchases/preview", "/api/v1/purchases"):
        response = client.post(
            path, headers={**headers, "Idempotency-Key": "sr-price-required"}, json=payload
        )
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == "invalid_purchase_line"
    assert _effects(client) == before


def test_item_percent_preview_uses_python_conversion_and_zero_is_not_defaulted():
    client, headers, _ = _workspace()
    response = client.post(
        f"/api/v1/inventory/items/{ITEM_ID}/cost-preview",
        headers=headers,
        json={"branch_id": BRANCH_ID, "tax_percent": "0", "waste_percent": "10"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["tax_rate"] == "0.000000"
    assert response.json()["waste_rate"] == "0.100000"


@pytest.mark.parametrize("value", ["bad-date", "2026-02-30", ""])
def test_purchase_invalid_date_fails_without_partial_state(value):
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = {**_purchase_payload(suppliers[0], presentation["id"]), "document_date": value}
    before = _effects(client)
    for endpoint in ("/api/v1/purchases/preview", "/api/v1/purchases"):
        response = client.post(
            endpoint, headers={**headers, "Idempotency-Key": "invalid-date-command"}, json=payload
        )
        assert response.status_code == 409, response.text
    assert _effects(client) == before


@pytest.mark.parametrize(
    "component_patch",
    [
        {"net_quantity": "NaN"},
        {"unit_id": "missing-unit"},
        {"waste_percent": "100"},
        {"waste_rate": "-0.1"},
    ],
)
def test_versioned_recipe_writer_and_preview_reject_invalid_components(component_patch):
    client, headers, _ = _workspace()
    product = "018f6f73-2d0a-74f0-8f1c-000000000111"
    active = client.get(
        f"/api/v1/products/{product}/recipe?branch_id={BRANCH_ID}", headers=headers
    ).json()
    payload = {
        "branch_id": BRANCH_ID,
        "yield_quantity": "1",
        "yield_unit_id": PACKAGE_UNIT_ID,
        "components": [
            {
                "item_id": ITEM_ID,
                "unit_id": BASE_UNIT_ID,
                "net_quantity": "9",
                "waste_rate": "0",
                **component_patch,
            }
        ],
    }
    if "waste_percent" in component_patch:
        payload["components"][0].pop("waste_rate")
    before = _effects(client)
    preview = client.post(f"/api/v1/recipes/{product}/preview", headers=headers, json=payload)
    assert preview.status_code == 409, preview.text
    persisted = client.put(
        f"/api/v1/products/{product}/recipe",
        headers={**headers, "Idempotency-Key": "recipe-invalid-workspace"},
        json={**payload, "expected_active_recipe_id": active.get("id")},
    )
    assert persisted.status_code in {409, 422}, persisted.text
    assert _effects(client) == before


def test_presentation_reader_excludes_other_branch_items():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    with _test_session_factory(client)() as session:
        branch = dict(
            session.execute(sa.select(models.branches).where(models.branches.c.id == BRANCH_ID))
            .mappings()
            .one()
        )
        other_branch = "018f6f73-2d0a-74f0-8f1c-000000008803"
        session.execute(
            models.branches.insert().values(**{**branch, "id": other_branch, "code": "SR-OTHER"})
        )
        item = dict(
            session.execute(
                sa.select(models.inventory_items).where(models.inventory_items.c.id == ITEM_ID)
            )
            .mappings()
            .one()
        )
        item_id = "018f6f73-2d0a-74f0-8f1c-000000008811"
        session.execute(
            models.inventory_items.insert().values(
                **{
                    **item,
                    "id": item_id,
                    "sku": "SR-LOCAL",
                    "catalog_scope": "branch",
                    "source_branch_id": other_branch,
                }
            )
        )
        session.execute(
            models.purchase_presentations.update()
            .where(models.purchase_presentations.c.id == presentation["id"])
            .values(item_id=item_id)
        )
        session.commit()
    response = client.get("/api/v1/purchase-presentations?branch_id=" + BRANCH_ID, headers=headers)
    assert response.status_code == 200, response.text
    assert presentation["id"] not in {row["id"] for row in response.json()}


def test_purchase_creation_rolls_back_domain_when_receipt_write_fails(monkeypatch):
    from sqlalchemy.orm import Session

    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    before = _effects(client)
    original = Session.execute

    def fail_receipt(session, statement, *args, **kwargs):
        if getattr(
            getattr(statement, "table", None), "name", None
        ) == "purchase_create_commands" and getattr(statement, "is_insert", False):
            raise RuntimeError("synthetic receipt failure")
        return original(session, statement, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Session, "execute", fail_receipt)
        with pytest.raises(RuntimeError, match="synthetic receipt failure"):
            client.post(
                "/api/v1/purchases",
                headers={**headers, "Idempotency-Key": "sr-rollback-receipt"},
                json=_purchase_payload(suppliers[0], presentation["id"]),
            )
    assert _effects(client) == before


def test_missing_item_preview_rates_are_not_inferred():
    client, headers, _ = _workspace()
    before = _effects(client)
    for rates in ({}, {"tax_rate": "0"}, {"waste_rate": "0"}):
        response = client.post(
            f"/api/v1/inventory/items/{ITEM_ID}/cost-preview",
            headers=headers,
            json={"branch_id": BRANCH_ID, **rates},
        )
        assert response.status_code == 409, response.text
    assert _effects(client) == before


def test_reviewed_purchase_rejects_catalog_change_and_recovers_original_result():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = _purchase_payload(suppliers[0], presentation["id"])
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload).json()
    updated = client.put(
        "/api/v1/purchase-presentations/" + presentation["id"],
        headers=headers,
        json={"base_unit_yield": "10"},
    )
    assert updated.status_code == 200, updated.text
    before = _effects(client)
    command_headers = {
        **headers,
        "Idempotency-Key": "sr-reviewed-catalog-change",
        "If-Purchase-Preview": preview["context_fingerprint"],
    }
    changed = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert changed.status_code == 409, changed.text
    assert changed.json()["detail"]["code"] == "purchase_preview_changed"
    assert _effects(client) == before
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload).json()
    command_headers["If-Purchase-Preview"] = preview["context_fingerprint"]
    created = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert created.status_code == 200, created.text
    assert created.json()["lines"][0]["base_quantity"] == "20.000000"
    assert (
        client.put(
            "/api/v1/purchase-presentations/" + presentation["id"],
            headers=headers,
            json={"base_unit_yield": "7"},
        ).status_code
        == 200
    )
    before_replay = _effects(client)
    replay = client.post("/api/v1/purchases", headers=command_headers, json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json() == created.json()
    assert _effects(client) == before_replay


@pytest.mark.parametrize(
    "field,value",
    [
        ("folio", None),
        ("payment_method", None),
        ("document_type", None),
        ("paid_from_cash", "false"),
    ],
)
def test_new_purchase_capture_rejects_invalid_header_types(field, value):
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    payload = {**_purchase_payload(suppliers[0], presentation["id"]), field: value}
    before = _effects(client)
    for path in ("/api/v1/purchases/preview", "/api/v1/purchases"):
        response = client.post(
            path, headers={**headers, "Idempotency-Key": "sr-invalid-header"}, json=payload
        )
        assert response.status_code == 409, response.text
    assert _effects(client) == before


def test_three_line_cash_receipt_has_exact_prior_weighted_cost_and_compensation():
    from restaurant_os.operations import _now
    from test_platform_api import _open_shift

    client, headers, suppliers = _workspace()
    factory = _test_session_factory(client)
    with factory() as session:
        movement = dict(
            session.execute(
                sa.select(models.inventory_movements).where(
                    models.inventory_movements.c.item_id == ITEM_ID
                )
            )
            .mappings()
            .first()
        )
        warehouse_id = movement["warehouse_id"]
        session.execute(
            models.inventory_movements.delete().where(
                models.inventory_movements.c.item_id == ITEM_ID
            )
        )
        session.execute(
            models.inventory_movements.insert().values(
                **{
                    **movement,
                    "quantity_delta": Decimal("10"),
                    "unit_cost": Decimal("2"),
                    "total_cost": Decimal("20"),
                }
            )
        )
        session.execute(
            models.inventory_cost_states.delete().where(
                models.inventory_cost_states.c.item_id == ITEM_ID
            )
        )
        session.execute(
            models.inventory_cost_states.insert().values(
                branch_id=BRANCH_ID,
                warehouse_id=warehouse_id,
                item_id=ITEM_ID,
                quantity_on_hand=Decimal("10"),
                average_unit_cost=Decimal("2"),
                last_unit_cost=Decimal("2"),
                updated_at=_now(),
            )
        )
        session.commit()
    assert _open_shift(client, opening_cash_cents=200000, headers=headers).status_code == 200
    presentations = []
    for index, base_yield in enumerate(("10", "5")):
        response = client.post(
            "/api/v1/purchase-presentations",
            headers=headers,
            json={
                **_presentation(suppliers[0]),
                "code": "SR-CASH-" + str(index),
                "base_unit_yield": base_yield,
                "usable_content": base_yield,
            },
        )
        assert response.status_code == 200, response.text
        presentations.append(response.json()["id"])
    payload = _purchase_payload(suppliers[0], presentations[0])
    payload["lines"][1]["presentation_id"] = presentations[1]
    payload.update(paid_from_cash=True, payment_method="cash")
    created = client.post(
        "/api/v1/purchases",
        headers={**headers, "Idempotency-Key": "sr-prior-cash-create"},
        json=payload,
    )
    assert created.status_code == 200, created.text
    confirm_headers = {**headers, "Idempotency-Key": "sr-prior-cash-confirm"}
    path = "/api/v1/purchases/" + created.json()["id"]
    confirmed = client.post(
        path + "/confirm", headers=confirm_headers, json={"register_id": "CAJA-01"}
    )
    assert confirmed.status_code == 200, confirmed.text
    assert len(confirmed.json()["inventory_movements"]) == 3
    assert confirmed.json()["cash_movements"][0]["amount_cents"] == 56202
    with factory() as session:
        state = (
            session.execute(
                sa.select(models.inventory_cost_states).where(
                    models.inventory_cost_states.c.item_id == ITEM_ID
                )
            )
            .mappings()
            .one()
        )
        assert state["quantity_on_hand"] == Decimal("40")
        assert state["average_unit_cost"] == Decimal("13.471125")
    before_replay = _effects(client)
    assert (
        client.post(
            path + "/confirm", headers=confirm_headers, json={"register_id": "CAJA-01"}
        ).status_code
        == 200
    )
    assert _effects(client) == before_replay
    cancelled = client.post(
        path + "/cancel", headers=headers, json={"reason": "Synthetic compensation"}
    )
    assert cancelled.status_code == 200, cancelled.text
    assert len(cancelled.json()["inventory_movements"]) == 6
    assert len(cancelled.json()["cash_movements"]) == 2
    with factory() as session:
        quantity = session.scalar(
            sa.select(sa.func.sum(models.inventory_movements.c.quantity_delta)).where(
                models.inventory_movements.c.item_id == ITEM_ID
            )
        )
        assert quantity == Decimal("10")


def test_general_discount_percent_applies_to_gross_total_prorates_inventory_and_confirms():
    from test_platform_api import _open_shift

    client, headers, suppliers = _workspace()
    assert _open_shift(client, opening_cash_cents=200000, headers=headers).status_code == 200
    presentation = client.post(
        "/api/v1/purchase-presentations",
        headers=headers,
        json={
            **_presentation(suppliers[0]),
            "code": "SR-GENDISC-1",
            "base_unit_yield": "10",
            "usable_content": "10",
        },
    ).json()
    payload = {
        "branch_id": BRANCH_ID,
        "supplier_id": suppliers[0],
        "document_type": "invoice",
        "folio": "GENDISC-001",
        "document_date": "2026-11-28",
        "payment_method": "cash",
        "paid_from_cash": True,
        "general_discount_percent": "10",
        "lines": [
            {
                "presentation_id": presentation["id"],
                "quantity": "2",
                "unit_price": "100",
                "discount": "0",
                "tax": "32",
            },
            {
                "presentation_id": presentation["id"],
                "quantity": "1",
                "unit_price": "100",
                "discount": "0",
                "tax": "16",
            },
        ],
    }
    # Subtotal = 300, tax_total = 48, gross_total = 348.
    # 10% of 348 = 34.80 -> total = 313.20.
    # Line 1 gross = 232 (2/3 of 348) -> alloc 23.20 -> inv_cost 176.80, total 208.80.
    # Line 2 gross = 116 (1/3 of 348) -> alloc 11.60 -> inv_cost 88.40, total 104.40.
    preview = client.post("/api/v1/purchases/preview", headers=headers, json=payload)
    assert preview.status_code == 200, preview.text
    preview_data = preview.json()
    assert Decimal(preview_data["general_discount_percent"]) == Decimal("10")
    assert Decimal(preview_data["subtotal"]) == Decimal("300")
    assert Decimal(preview_data["tax_total"]) == Decimal("48")
    assert Decimal(preview_data["discount_total"]) == Decimal("34.80")
    assert Decimal(preview_data["total"]) == Decimal("313.20")
    assert preview_data["cash_total_cents"] == 31320
    assert Decimal(preview_data["lines"][0]["inventory_cost"]) == Decimal("176.80")
    assert Decimal(preview_data["lines"][0]["cost_per_base_unit"]) == Decimal("8.84")
    assert Decimal(preview_data["lines"][0]["line_total"]) == Decimal("208.80")
    assert Decimal(preview_data["lines"][1]["inventory_cost"]) == Decimal("88.40")
    assert Decimal(preview_data["lines"][1]["cost_per_base_unit"]) == Decimal("8.84")
    assert Decimal(preview_data["lines"][1]["line_total"]) == Decimal("104.40")

    created = client.post(
        "/api/v1/purchases",
        headers={
            **headers,
            "Idempotency-Key": "sr-gendisc-create-1",
            "If-Purchase-Preview": preview_data["context_fingerprint"],
        },
        json=payload,
    )
    assert created.status_code == 200, created.text
    doc = created.json()
    assert Decimal(doc["general_discount_percent"]) == Decimal("10")
    assert Decimal(doc["discount_total"]) == Decimal("34.80")
    assert Decimal(doc["total"]) == Decimal("313.20")

    # Update draft to 15% general discount and verify versioned update preserves exact math
    updated_payload = {**payload, "general_discount_percent": "15"}
    updated_preview = client.post(
        "/api/v1/purchases/preview", headers=headers, json=updated_payload
    ).json()
    assert Decimal(updated_preview["discount_total"]) == Decimal("52.20")
    assert Decimal(updated_preview["total"]) == Decimal("295.80")
    updated = client.put(
        f"/api/v1/purchases/{doc['id']}",
        headers={
            **headers,
            "Idempotency-Key": "sr-gendisc-update-1",
            "If-Purchase-Preview": updated_preview["context_fingerprint"],
        },
        json={**updated_payload, "expected_version": 1},
    )
    assert updated.status_code == 200, updated.text
    assert Decimal(updated.json()["general_discount_percent"]) == Decimal("15")
    assert Decimal(updated.json()["total"]) == Decimal("295.80")

    # Confirm receipt and verify cash withdrawal and inventory movements use discounted amounts
    confirmed = client.post(
        f"/api/v1/purchases/{doc['id']}/confirm",
        headers={**headers, "Idempotency-Key": "sr-gendisc-confirm-1"},
        json={"register_id": "CAJA-01", "expected_version": 2},
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_doc = confirmed.json()
    assert confirmed_doc["cash_movements"][0]["amount_cents"] == 29580
    total_inv_cost = sum(
        Decimal(str(m["total_cost"])) for m in confirmed_doc["inventory_movements"]
    )
    assert total_inv_cost == Decimal("247.80")


def test_general_discount_percent_rejects_line_discount_conflict_and_out_of_range():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    base_payload = {
        "branch_id": BRANCH_ID,
        "supplier_id": suppliers[0],
        "document_type": "invoice",
        "folio": "GENDISC-ERR-1",
        "document_date": "2026-11-28",
        "payment_method": "other",
        "paid_from_cash": False,
        "lines": [
            {
                "presentation_id": presentation["id"],
                "quantity": "2",
                "unit_price": "100",
                "discount": "5",
                "tax": "0",
            }
        ],
    }
    before = _effects(client)
    conflict = client.post(
        "/api/v1/purchases/preview",
        headers=headers,
        json={**base_payload, "general_discount_percent": "10"},
    )
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["detail"]["code"] == "purchase_discount_conflict"

    for invalid_pct in ("100.01", "-1", "abc"):
        rejected = client.post(
            "/api/v1/purchases/preview",
            headers=headers,
            json={
                **base_payload,
                "general_discount_percent": invalid_pct,
                "lines": [{**base_payload["lines"][0], "discount": "0"}],
            },
        )
        assert rejected.status_code == 409, rejected.text
        assert rejected.json()["detail"]["code"] == "invalid_purchase_discount"
    assert _effects(client) == before


def test_general_discount_percent_100_percent_and_proration_residual_reconcile():
    client, headers, suppliers = _workspace()
    presentation = client.post(
        "/api/v1/purchase-presentations", headers=headers, json=_presentation(suppliers[0])
    ).json()
    # 3 equal lines with 33.33% general discount -> residual absorbed on last non-zero line
    line_item = {
        "presentation_id": presentation["id"],
        "quantity": "1",
        "unit_price": "10",
        "discount": "0",
        "tax": "0",
    }
    residual_payload = {
        "branch_id": BRANCH_ID,
        "supplier_id": suppliers[0],
        "document_type": "invoice",
        "folio": "GENDISC-RESIDUAL",
        "document_date": "2026-11-28",
        "payment_method": "other",
        "paid_from_cash": False,
        "general_discount_percent": "33.33",
        "lines": [line_item, line_item, line_item],
    }
    res_preview = client.post("/api/v1/purchases/preview", headers=headers, json=residual_payload)
    assert res_preview.status_code == 200, res_preview.text
    res_data = res_preview.json()
    sum_lines = sum(Decimal(line["line_total"]) for line in res_data["lines"])
    assert sum_lines == Decimal(res_data["total"])

    # 100% discount with tax > 0: total = 0, inventory_cost = 0 (never negative)
    full_payload = {
        **residual_payload,
        "folio": "GENDISC-100",
        "general_discount_percent": "100",
        "lines": [
            {
                "presentation_id": presentation["id"],
                "quantity": "1",
                "unit_price": "100",
                "discount": "0",
                "tax": "16",
            }
        ],
    }
    full_preview = client.post("/api/v1/purchases/preview", headers=headers, json=full_payload)
    assert full_preview.status_code == 200, full_preview.text
    full_data = full_preview.json()
    assert Decimal(full_data["total"]) == Decimal("0")
    assert Decimal(full_data["lines"][0]["inventory_cost"]) == Decimal("0")
    assert Decimal(full_data["lines"][0]["line_total"]) == Decimal("0")
