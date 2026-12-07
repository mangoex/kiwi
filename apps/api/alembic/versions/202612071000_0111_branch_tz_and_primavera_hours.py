"""Migrate Sinaloa branch timezones to America/Mazatlan and persist La Primavera hours.

Revision ID: 0111_branch_tz_and_primavera_hours
Revises: 0110_mixed_payments_atomic
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op

revision: str = "0111_branch_tz_and_primavera_hours"
down_revision: str | None = "0110_mixed_payments_atomic"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFAULT_SCHEDULE: tuple[tuple[int, bool, str | None, str | None], ...] = (
    (0, True, "07:00", "18:00"),
    (1, True, "07:00", "18:00"),
    (2, True, "07:00", "18:00"),
    (3, True, "07:00", "18:00"),
    (4, True, "07:00", "18:00"),
    (5, True, "07:30", "16:00"),
    (6, False, None, None),
)
LA_PRIMAVERA_SCHEDULE: tuple[tuple[int, bool, str | None, str | None], ...] = tuple(
    (day, True, "08:00", "16:00") for day in range(7)
)
LA_PRIMAVERA_BRANCH_ID = "6bf77697-8270-4cbc-b5a5-b389ba26e3af"
AUDIT_ACTION = "migration.0111_branch_tz_and_primavera_hours"


def _fetch_branch_schedule(
    bind: sa.Connection, branch_id: str
) -> tuple[tuple[int, bool, str | None, str | None], ...]:
    rows = (
        bind.execute(
            sa.text(
                "SELECT day_of_week, is_open, open_time, close_time "
                "FROM branch_operating_hours "
                "WHERE branch_id = :branch_id "
                "ORDER BY day_of_week"
            ),
            {"branch_id": branch_id},
        )
        .mappings()
        .all()
    )
    return tuple(
        (int(row["day_of_week"]), bool(row["is_open"]), row["open_time"], row["close_time"])
        for row in rows
    )


def _replace_branch_schedule(
    bind: sa.Connection,
    *,
    branch_id: str,
    organization_id: str,
    schedule: tuple[tuple[int, bool, str | None, str | None], ...],
    now: datetime,
) -> None:
    bind.execute(
        sa.text("DELETE FROM branch_operating_hours WHERE branch_id = :branch_id"),
        {"branch_id": branch_id},
    )
    for day_of_week, is_open, open_time, close_time in schedule:
        bind.execute(
            sa.text(
                "INSERT INTO branch_operating_hours "
                "(branch_id, day_of_week, organization_id, is_open, open_time, close_time, updated_at) "
                "VALUES (:branch_id, :day_of_week, :organization_id, :is_open, :open_time, :close_time, :updated_at)"
            ),
            {
                "branch_id": branch_id,
                "day_of_week": day_of_week,
                "organization_id": organization_id,
                "is_open": is_open,
                "open_time": open_time,
                "close_time": close_time,
                "updated_at": now,
            },
        )


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.alter_column(
            "branches",
            "timezone",
            existing_type=sa.String(64),
            existing_nullable=False,
            server_default="America/Mazatlan",
        )

    now = datetime.now(timezone.utc)
    tz_migrated_by_org: dict[str, list[str]] = {}
    sinaloa_rows = (
        bind.execute(
            sa.text(
                "SELECT id, organization_id FROM branches "
                "WHERE timezone = 'America/Chihuahua' "
                "AND (LOWER(COALESCE(state, '')) LIKE '%sinaloa%' "
                "OR LOWER(COALESCE(city, '')) LIKE '%culiac%')"
            )
        )
        .mappings()
        .all()
    )
    for row in sinaloa_rows:
        bid = str(row["id"])
        org_id = str(row["organization_id"])
        bind.execute(
            sa.text(
                "UPDATE branches SET timezone = 'America/Mazatlan' "
                "WHERE id = :branch_id AND timezone = 'America/Chihuahua'"
            ),
            {"branch_id": bid},
        )
        tz_migrated_by_org.setdefault(org_id, []).append(bid)

    primavera_migrated_by_org: dict[str, list[str]] = {}
    primavera_rows = (
        bind.execute(
            sa.text(
                "SELECT id, organization_id FROM branches "
                "WHERE id = :primavera_id OR LOWER(TRIM(name)) = 'la primavera'"
            ),
            {"primavera_id": LA_PRIMAVERA_BRANCH_ID},
        )
        .mappings()
        .all()
    )
    for row in primavera_rows:
        bid = str(row["id"])
        org_id = str(row["organization_id"])
        existing = _fetch_branch_schedule(bind, bid)
        if len(existing) != 7 or existing == DEFAULT_SCHEDULE:
            _replace_branch_schedule(
                bind,
                branch_id=bid,
                organization_id=org_id,
                schedule=LA_PRIMAVERA_SCHEDULE,
                now=now,
            )
            primavera_migrated_by_org.setdefault(org_id, []).append(bid)

    for org_id in sorted(set(tz_migrated_by_org) | set(primavera_migrated_by_org)):
        audit_id = str(uuid5(NAMESPACE_URL, f"restaurantos:migration:{revision}:{org_id}"))
        exists = bind.execute(
            sa.text("SELECT 1 FROM audit_events WHERE id = :id"),
            {"id": audit_id},
        ).first()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO audit_events "
                    "(id, organization_id, branch_id, actor_user_id, action, entity_type, "
                    "entity_id, payload, correlation_id, created_at) "
                    "VALUES (:id, :organization_id, NULL, NULL, :action, 'organization', "
                    ":entity_id, :payload, NULL, :created_at)"
                ).bindparams(sa.bindparam("payload", type_=sa.JSON())),
                {
                    "id": audit_id,
                    "organization_id": org_id,
                    "action": AUDIT_ACTION,
                    "entity_id": org_id,
                    "payload": {
                        "revision": revision,
                        "timezone_migrated_branch_ids": tz_migrated_by_org.get(org_id, []),
                        "primavera_hours_migrated_branch_ids": primavera_migrated_by_org.get(
                            org_id, []
                        ),
                    },
                    "created_at": now,
                },
            )


def downgrade() -> None:
    bind = op.get_bind()
    now = datetime.now(timezone.utc)
    audit_rows = (
        bind.execute(
            sa.text(
                "SELECT id, organization_id, payload FROM audit_events WHERE action = :action"
            ),
            {"action": AUDIT_ACTION},
        )
        .mappings()
        .all()
    )
    for row in audit_rows:
        raw_payload = row["payload"]
        payload = json.loads(raw_payload) if isinstance(raw_payload, str) else (raw_payload or {})
        for bid in payload.get("timezone_migrated_branch_ids", []):
            bind.execute(
                sa.text(
                    "UPDATE branches SET timezone = 'America/Chihuahua' "
                    "WHERE id = :branch_id AND timezone = 'America/Mazatlan'"
                ),
                {"branch_id": bid},
            )
        for bid in payload.get("primavera_hours_migrated_branch_ids", []):
            current = _fetch_branch_schedule(bind, str(bid))
            if current == LA_PRIMAVERA_SCHEDULE:
                org_id = bind.execute(
                    sa.text("SELECT organization_id FROM branches WHERE id = :branch_id"),
                    {"branch_id": bid},
                ).scalar_one_or_none()
                if org_id is not None:
                    _replace_branch_schedule(
                        bind,
                        branch_id=str(bid),
                        organization_id=str(org_id),
                        schedule=DEFAULT_SCHEDULE,
                        now=now,
                    )

    bind.execute(
        sa.text("DELETE FROM audit_events WHERE action = :action"),
        {"action": AUDIT_ACTION},
    )
    if bind.dialect.name == "postgresql":
        op.alter_column(
            "branches",
            "timezone",
            existing_type=sa.String(64),
            existing_nullable=False,
            server_default="America/Chihuahua",
        )
