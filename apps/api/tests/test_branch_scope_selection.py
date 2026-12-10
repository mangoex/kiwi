"""Focused BRANCH-SCOPE-001 selection and POS module-visibility regressions."""

from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

import pytest
import sqlalchemy as sa
from restaurant_os import models
from restaurant_os.config import get_settings
from restaurant_os.operations import ORGANIZATION_ID
from test_platform_api import (
    ADMIN_ROLE_ID,
    ADMIN_USER_ID,
    BRANCH_ID,
    _admin_headers,
    _branch_admin_fixture,
    _client_with_seeded_database,
    _login_headers,
    _test_session_factory,
)

SELECT_PERMISSION_ID = str(uuid5(NAMESPACE_URL, "restaurantos:permission:pos.branch.select"))


def test_disabled_rollout_explains_selection_without_granting_it(monkeypatch) -> None:
    monkeypatch.setenv("RESTAURANTOS_BRANCH_SCOPE_V2_ENABLED", "false")
    get_settings.cache_clear()
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    with _test_session_factory(client)() as session:
        _grant_selection(session, ADMIN_ROLE_ID, workspace=False)
    profile = client.get("/api/v1/auth/session", headers=_admin_headers()).json()
    assert profile["scope"]["can_select_branch"] is False
    assert profile["scope"]["branch_selection_block_reason"] == "rollout_disabled"
    assert len(profile["allowed_branches"]) == 2
    denied = client.post(
        "/api/v1/auth/branch-selections",
        headers={
            **_admin_headers(),
            "Idempotency-Key": "pilot-rollout-disabled",
        },
        json={"target_branch_id": fixture["branch_id"], "expected_authorization_version": 1},
    )
    assert denied.status_code != 200


@pytest.fixture(autouse=True)
def enabled_workspace_rollout(monkeypatch):
    monkeypatch.setenv("RESTAURANTOS_BRANCH_SCOPE_V2_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _grant_selection(session, role_id: str, *, workspace: bool) -> None:
    if not session.execute(
        sa.select(models.permissions.c.id).where(models.permissions.c.code == "pos.branch.select")
    ).scalar_one_or_none():
        session.execute(
            models.permissions.insert().values(
                id=SELECT_PERMISSION_ID,
                code="pos.branch.select",
                description="Seleccionar una sucursal autorizada en POS.",
                created_at=datetime(2026, 10, 10, tzinfo=timezone.utc),
            )
        )
    session.execute(
        models.role_permissions.insert().values(role_id=role_id, permission_id=SELECT_PERMISSION_ID)
    )
    if workspace or not session.scalar(
        sa.select(models.role_authority_grants.c.role_id).where(
            models.role_authority_grants.c.role_id == role_id
        )
    ):
        session.execute(
            models.role_authority_grants.insert().values(
                role_id=role_id,
                authority_kind="organization_branch_workspaces"
                if workspace
                else "organization_all_permissions",
                created_at=datetime(2026, 10, 10, tzinfo=timezone.utc),
            )
        )
    session.commit()


def test_governed_corporate_owner_selects_branch_through_explicit_command() -> None:
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    with _test_session_factory(client)() as session:
        _grant_selection(session, ADMIN_ROLE_ID, workspace=False)

    profile = client.get("/api/v1/auth/session", headers=_admin_headers()).json()
    assert profile["scope"]["can_select_branch"] is True
    assert profile["scope"]["authorization_version"] == 1
    assert set(profile["scope"]["allowed_branch_ids"]) == {BRANCH_ID, fixture["branch_id"]}

    selected = client.post(
        "/api/v1/auth/branch-selections",
        headers={**_admin_headers(), "Idempotency-Key": "branch-select-admin-norte"},
        json={
            "target_branch_id": fixture["branch_id"],
            "expected_authorization_version": 1,
        },
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["active_branch"]["id"] == fixture["branch_id"]

    replay = client.post(
        "/api/v1/auth/branch-selections",
        headers={**_admin_headers(), "Idempotency-Key": "branch-select-admin-norte"},
        json={
            "target_branch_id": fixture["branch_id"],
            "expected_authorization_version": 1,
        },
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["active_branch"]["id"] == fixture["branch_id"]
    conflict = client.post(
        "/api/v1/auth/branch-selections",
        headers={**_admin_headers(), "Idempotency-Key": "branch-select-admin-norte"},
        json={
            "current_branch_id": fixture["branch_id"],
            "target_branch_id": BRANCH_ID,
            "expected_authorization_version": 1,
        },
    )
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["detail"]["code"] == "idempotency_conflict"
    with _test_session_factory(client)() as session:
        assert (
            session.execute(
                sa.select(sa.func.count()).select_from(models.branch_selection_commands)
            ).scalar_one()
            == 1
        )
        assert (
            session.execute(
                sa.select(sa.func.count())
                .select_from(models.audit_events)
                .where(models.audit_events.c.action == "auth.branch_selected")
            ).scalar_one()
            == 1
        )


def test_branch_supervisor_needs_persisted_workspace_grant_to_select() -> None:
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    with _test_session_factory(client)() as session:
        role_id = session.execute(
            sa.select(models.user_roles.c.role_id).where(
                models.user_roles.c.user_id == fixture["supervisor_id"]
            )
        ).scalar_one()
        _grant_selection(session, str(role_id), workspace=True)

    headers = _login_headers(client, "supervisor.norte@kiwi.local", "Temporal123+")
    profile = client.get("/api/v1/auth/session", headers=headers).json()
    assert profile["scope"]["can_select_branch"] is True
    assert profile["scope"]["level"] == "branch"
    assert profile["scope"]["home_branch_id"] == fixture["branch_id"]
    assert set(profile["scope"]["allowed_branch_ids"]) == {BRANCH_ID, fixture["branch_id"]}

    legacy_get = client.get(
        "/api/v1/auth/session",
        params={"branch_id": BRANCH_ID},
        headers=headers,
    )
    assert legacy_get.status_code == 409, legacy_get.text
    assert legacy_get.json()["detail"]["code"] == "branch_selection_requires_command"

    selected = client.post(
        "/api/v1/auth/branch-selections",
        headers={**headers, "Idempotency-Key": "branch-select-supervisor-piloto"},
        json={
            "current_branch_id": fixture["branch_id"],
            "target_branch_id": BRANCH_ID,
            "expected_authorization_version": 1,
        },
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["active_branch"]["id"] == BRANCH_ID


def test_fixed_branch_profile_cannot_select_another_branch() -> None:
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    headers = _login_headers(client, "supervisor.norte@kiwi.local", "Temporal123+")

    profile = client.get("/api/v1/auth/session", headers=headers).json()
    assert profile["scope"]["can_select_branch"] is False
    assert profile["scope"]["branch_selection_block_reason"] == "single_branch"
    assert profile["scope"]["allowed_branch_ids"] == [fixture["branch_id"]]
    denied = client.post(
        "/api/v1/auth/branch-selections",
        headers={**headers, "Idempotency-Key": "branch-select-fixed-supervisor"},
        json={
            "current_branch_id": fixture["branch_id"],
            "target_branch_id": BRANCH_ID,
            "expected_authorization_version": 1,
        },
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["detail"]["code"] == "permission_denied"
    with _test_session_factory(client)() as session:
        assert (
            session.execute(
                sa.select(sa.func.count()).select_from(models.branch_selection_commands)
            ).scalar_one()
            == 0
        )


def test_open_shift_blocks_branch_selection_without_changing_context() -> None:
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    with _test_session_factory(client)() as session:
        _grant_selection(session, ADMIN_ROLE_ID, workspace=False)
        session.execute(
            models.cash_shifts.insert().values(
                id="018f6f73-2d0a-74f0-8f1c-000000009977",
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                register_code="QA-SWITCH",
                status="OPEN",
                opening_cash_cents=0,
                cashier_user_id=ADMIN_USER_ID,
                opened_at=datetime(2026, 10, 10, tzinfo=timezone.utc),
                closed_at=None,
                created_at=datetime(2026, 10, 10, tzinfo=timezone.utc),
            )
        )
        session.commit()

    blocked = client.post(
        "/api/v1/auth/branch-selections",
        headers={**_admin_headers(), "Idempotency-Key": "branch-select-open-shift"},
        json={
            "target_branch_id": fixture["branch_id"],
            "expected_authorization_version": 1,
        },
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["detail"]["code"] == "branch_switch_open_shift"
    with _test_session_factory(client)() as session:
        assert (
            session.execute(
                sa.select(sa.func.count()).select_from(models.branch_selection_commands)
            ).scalar_one()
            == 0
        )


def test_session_hides_unconfigured_pos_modules_and_requires_branch_mapping() -> None:
    client = _client_with_seeded_database()
    now = datetime(2026, 10, 10, tzinfo=timezone.utc)
    with _test_session_factory(client)() as session:
        session.execute(
            models.channel_integrations.insert().values(
                id="018f6f73-2d0a-74f0-8f1c-000000009971",
                organization_id=ORGANIZATION_ID,
                provider="RAPPI",
                is_enabled=True,
                environment="sandbox",
                client_id=None,
                client_secret=None,
                webhook_secret=None,
                auto_accept=True,
                default_prep_time_minutes=20,
                created_at=now,
                updated_at=now,
            )
        )
        session.execute(
            models.channel_store_mappings.insert().values(
                id="018f6f73-2d0a-74f0-8f1c-000000009972",
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                provider="RAPPI",
                external_store_id="rappi-qa",
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()

    modules = client.get("/api/v1/auth/session", headers=_admin_headers()).json()["pos_modules"]
    assert modules == {
        "uber_eats": False,
        "didi_food": False,
        "rappi": True,
        "invoicing": False,
    }


def test_admin_branch_selection_works_with_v2_rollout_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RESTAURANTOS_BRANCH_SCOPE_V2_ENABLED", "false")
    get_settings.cache_clear()
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    with _test_session_factory(client)() as session:
        _grant_selection(session, ADMIN_ROLE_ID, workspace=False)

    initial = client.get("/api/v1/auth/session", headers=_admin_headers())
    assert initial.status_code == 200, initial.text
    initial_body = initial.json()
    assert initial_body["scope"]["can_select_branch"] is False
    assert initial_body["scope"]["branch_selection_block_reason"] == "rollout_disabled"
    assert initial_body["admin_capabilities"]["admin.branch.select"] is True
    initial_branch_id = initial_body["active_branch"]["id"]
    other_branch_id = (
        BRANCH_ID if initial_branch_id == fixture["branch_id"] else fixture["branch_id"]
    )

    # POS V2 endpoint remains disabled
    v2_denied = client.post(
        "/api/v1/auth/branch-selections",
        headers={**_admin_headers(), "Idempotency-Key": "admin-v2-still-disabled"},
        json={"target_branch_id": other_branch_id, "expected_authorization_version": 1},
    )
    assert v2_denied.status_code == 409
    assert v2_denied.json()["detail"]["code"] == "branch_scope_v2_disabled"

    # Admin branch selection succeeds and persists across GET /auth/session
    selected = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**_admin_headers(), "Idempotency-Key": "admin-branch-select-other"},
        json={"target_branch_id": other_branch_id, "expected_authorization_version": 1},
    )
    assert selected.status_code == 200, selected.text
    assert selected.headers.get("cache-control") == "no-store"
    selected_body = selected.json()
    assert selected_body["active_branch"]["id"] == other_branch_id
    assert selected_body.get("branch_workspace_context") is None

    reloaded = client.get("/api/v1/auth/session", headers=_admin_headers())
    assert reloaded.status_code == 200, reloaded.text
    assert reloaded.json()["active_branch"]["id"] == other_branch_id

    # Idempotent replay returns same branch; reused key with different target fails 409
    replay = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**_admin_headers(), "Idempotency-Key": "admin-branch-select-other"},
        json={"target_branch_id": other_branch_id, "expected_authorization_version": 1},
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["active_branch"]["id"] == other_branch_id

    conflict = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**_admin_headers(), "Idempotency-Key": "admin-branch-select-other"},
        json={"target_branch_id": initial_branch_id, "expected_authorization_version": 1},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "idempotency_conflict"

    # Stale authorization version is rejected
    stale = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**_admin_headers(), "Idempotency-Key": "admin-branch-select-stale"},
        json={"target_branch_id": initial_branch_id, "expected_authorization_version": 99},
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "authorization_version_conflict"

    # Audit event records mode=admin
    with _test_session_factory(client)() as session:
        audit_row = (
            session.execute(
                sa.select(models.audit_events)
                .where(models.audit_events.c.action == "auth.branch_selected")
                .order_by(models.audit_events.c.created_at.desc())
            )
            .mappings()
            .first()
        )
        assert audit_row is not None
        assert audit_row["payload"]["mode"] == "admin"
        assert audit_row["payload"]["target_branch_id"] == other_branch_id


def test_admin_branch_selection_enforces_open_shift_and_single_branch_rbac(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RESTAURANTOS_BRANCH_SCOPE_V2_ENABLED", "false")
    get_settings.cache_clear()
    client = _client_with_seeded_database()
    fixture = _branch_admin_fixture(client)
    with _test_session_factory(client)() as session:
        _grant_selection(session, ADMIN_ROLE_ID, workspace=False)
        session.execute(
            models.cash_shifts.insert().values(
                id="018f6f73-2d0a-74f0-8f1c-000000009998",
                organization_id=ORGANIZATION_ID,
                branch_id=BRANCH_ID,
                register_code="QA-ADMIN-SWITCH",
                status="OPEN",
                opening_cash_cents=0,
                cashier_user_id=ADMIN_USER_ID,
                opened_at=datetime(2026, 10, 10, tzinfo=timezone.utc),
                closed_at=None,
                created_at=datetime(2026, 10, 10, tzinfo=timezone.utc),
            )
        )
        session.commit()

    blocked = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**_admin_headers(), "Idempotency-Key": "admin-select-open-shift"},
        json={"target_branch_id": fixture["branch_id"], "expected_authorization_version": 1},
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["detail"]["code"] == "branch_switch_open_shift"

    # Single-branch manager cannot use admin branch selection
    branch_headers = _login_headers(client, "supervisor.norte@kiwi.local", "Temporal123+")
    branch_profile = client.get("/api/v1/auth/session", headers=branch_headers).json()
    assert branch_profile["admin_capabilities"]["admin.branch.select"] is False
    denied = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**branch_headers, "Idempotency-Key": "branch-user-admin-select"},
        json={"target_branch_id": BRANCH_ID, "expected_authorization_version": 1},
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["detail"]["code"] == "permission_denied"

    # Nonexistent target_branch_id UUID returns 403 without FK violation on audit_events
    missing_branch = client.post(
        "/api/v1/auth/admin-branch-selection",
        headers={**_admin_headers(), "Idempotency-Key": "admin-select-missing-uuid"},
        json={
            "target_branch_id": "00000000-0000-0000-0000-000000000000",
            "expected_authorization_version": 1,
        },
    )
    assert missing_branch.status_code == 403, missing_branch.text
    assert missing_branch.json()["detail"]["code"] == "permission_denied"
    with _test_session_factory(client)() as session:
        denial_row = (
            session.execute(
                sa.select(models.audit_events)
                .where(models.audit_events.c.action == "authorization.denied")
                .order_by(models.audit_events.c.created_at.desc())
            )
            .mappings()
            .first()
        )
        assert denial_row is not None
        assert denial_row["payload"]["reason"] == "admin_branch_select_denied"
